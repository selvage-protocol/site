#!/usr/bin/env node
// The browser proof for the page's Content-Security-Policy.
//
// scripts/check-csp.py decides the policy against the page's markup, but a model
// cannot see whether a browser enforces it the way the model assumes. So this
// serves the built page through a proxy that applies the `headers` block out of
// `vercel.json` (`next start` does not apply it, only the host does), drives
// headless Chromium over CDP, and asserts:
//
//   1. the document response carries the policy from vercel.json, verbatim;
//   2. zero `securitypolicyviolation` events on `/`;
//   3. a same-origin synthetic `fetch` lands, so `connect-src` permits the
//      origin the Analytics and Speed Insights components report to;
//   4. `window.__next_f` is an object, so the inline bootstrap ran;
//   5. the page's own fonts arrived and resolve.
//
//   npm run build
//   CHROMIUM=/path/to/chromium node scripts/check-csp-browser.mjs
//
// Exit 0 prints what was observed. Exit 1 names the failed assertion. Exit 2
// means the check could not run at all.

import { spawn } from "node:child_process";
import { accessSync, constants, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync } from "node:fs";
import { createServer, request as httpRequest } from "node:http";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const PORT = Number(process.env.CSP_PORT || 3210);
const UPSTREAM = Number(process.env.CSP_UPSTREAM || 3211);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const children = [];
let profile = null;
let proxy = null;

function stopAll() {
  try {
    proxy?.close();
  } catch {
    /* already closed */
  }
  for (const child of children) {
    try {
      child.kill("SIGKILL");
    } catch {
      /* already gone */
    }
  }
  let removed = true;
  if (profile) {
    try {
      rmSync(profile, { recursive: true, force: true });
    } catch (error) {
      removed = false;
      console.error(`check-csp-browser: cannot remove profile ${profile}: ${error.message}`);
    }
    profile = null;
  }
  return removed;
}

async function giveUp(message) {
  console.error(`check-csp-browser: ${message}`);
  stopAll();
  process.exit(2);
}

async function fail(message) {
  console.error(`check-csp-browser: FAILED: ${message}`);
  stopAll();
  process.exit(1);
}

process.on("SIGINT", () => {
  stopAll();
  process.exit(130);
});
process.on("SIGTERM", () => {
  stopAll();
  process.exit(143);
});

function spawnChild(command, args, label) {
  const child = spawn(command, args, {
    stdio: ["ignore", "pipe", "pipe"],
    env: { ...process.env, NEXT_TELEMETRY_DISABLED: "1" },
  });
  child.label = label;
  child.on("error", (error) => {
    void giveUp(`${label} failed to start: ${error.message}`);
  });
  child.stdoutTail = "";
  child.stderrTail = "";
  child.stdout.on("data", (chunk) => {
    child.stdoutTail = (child.stdoutTail + chunk).slice(-8192);
  });
  child.stderr.on("data", (chunk) => {
    child.stderrTail = (child.stderrTail + chunk).slice(-8192);
  });
  children.push(child);
  return child;
}

const policyFile = process.env.VERCEL_JSON ?? join(root, "vercel.json");
const policyLabel = policyFile.startsWith(`${root}/`) ? policyFile.slice(root.length + 1) : policyFile;
let headers;
try {
  const vercel = JSON.parse(readFileSync(policyFile, "utf8"));
  headers = (vercel.headers ?? []).flatMap((block) => block.headers ?? []).map(({ key, value }) => [key, value]);
} catch (error) {
  await giveUp(`cannot read ${policyLabel}: ${error.message}`);
}
const declared = headers.find(([key]) => key.toLowerCase() === "content-security-policy")?.[1];
if (!declared) {
  await giveUp(`${policyLabel} declares no Content-Security-Policy; there is nothing to prove here`);
}

function executable(path) {
  try {
    return statSync(path).isFile() && accessSync(path, constants.X_OK) === undefined;
  } catch {
    return false;
  }
}

const chromium =
  process.env.CHROMIUM ??
  [
    ...(process.env.PATH ?? "")
      .split(delimiter)
      .flatMap((dir) =>
        ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"].map((name) => join(dir, name)),
      ),
    "/usr/local/share/chromium/chrome-linux/chrome",
  ].find(executable);
if (!chromium || !executable(chromium)) {
  await giveUp(
    `no Chromium found (CHROMIUM=${process.env.CHROMIUM ?? "unset"}). Set CHROMIUM or put chromium on PATH.`,
  );
}
if (!existsSync(join(root, ".next", "BUILD_ID"))) {
  await giveUp("no build to serve: run `npm run build` first");
}

async function answers(port) {
  try {
    const res = await fetch(`http://127.0.0.1:${port}/`);
    await res.text();
    return res.status === 200;
  } catch {
    return false;
  }
}

for (const port of [PORT, UPSTREAM]) {
  if (await answers(port)) {
    await giveUp(`127.0.0.1:${port} already answers; refusing a port this check did not bind`);
  }
}

spawnChild(join(root, "node_modules", ".bin", "next"), ["start", "-p", String(UPSTREAM)], "upstream");
let up = false;
for (let i = 0; i < 120 && !up; i += 1) {
  up = await answers(UPSTREAM);
  if (!up) await sleep(500);
}
if (!up) {
  await giveUp(`next start never answered on ${UPSTREAM}`);
}

proxy = createServer((incoming, outgoing) => {
  const upstream = httpRequest(
    { host: "127.0.0.1", port: UPSTREAM, path: incoming.url, method: incoming.method, headers: incoming.headers },
    (response) => {
      const sent = new Set(Object.keys(response.headers));
      const relayed = { ...response.headers };
      for (const [key, value] of headers) if (!sent.has(key.toLowerCase())) relayed[key] = value;
      outgoing.writeHead(response.statusCode ?? 502, relayed);
      response.pipe(outgoing);
    },
  );
  upstream.on("error", () => outgoing.destroy());
  incoming.pipe(upstream);
});
try {
  await new Promise((resolve, reject) => {
    proxy.once("error", reject);
    proxy.listen(PORT, "127.0.0.1", resolve);
  });
} catch (error) {
  await giveUp(`proxy cannot bind 127.0.0.1:${PORT}: ${error.message}`);
}

// ---- Chromium over CDP ----------------------------------------------------

const profileParent = process.env.TMPDIR || join(root, ".tmp");
mkdirSync(profileParent, { recursive: true });
profile = mkdtempSync(join(profileParent, "chrome-csp-check-"));
const debugPort = Number(process.env.CSP_DEBUG_PORT || 9333);
const debugDeadlineSeconds = Number(process.env.CSP_DEBUG_DEADLINE || 30);

const browser = spawnChild(
  chromium,
  [
    "--headless=new",
    `--remote-debugging-port=${debugPort}`,
    `--user-data-dir=${profile}`,
    "--no-sandbox",
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--no-first-run",
    "--no-default-browser-check",
    "--window-size=1000,900",
    "about:blank",
  ],
  "chromium",
);

let version = null;
const waitedFrom = Date.now();
while (Date.now() - waitedFrom < debugDeadlineSeconds * 1000) {
  const remaining = debugDeadlineSeconds * 1000 - (Date.now() - waitedFrom);
  if (remaining <= 0) break;
  try {
    const res = await fetch(`http://127.0.0.1:${debugPort}/json/version`, {
      signal: AbortSignal.timeout(Math.min(5000, remaining)),
    });
    if (res.ok) {
      const parsed = await res.json();
      if (Date.now() - waitedFrom < debugDeadlineSeconds * 1000) {
        version = parsed;
        break;
      }
    }
  } catch {
    /* not up yet */
  }
  if (browser.exitCode !== null || browser.signalCode !== null) break;
  const left = debugDeadlineSeconds * 1000 - (Date.now() - waitedFrom);
  if (left <= 0) break;
  await sleep(Math.min(100, left));
}
if (!version) {
  await giveUp(
    `CHROMIUM never opened a debugging port. Stderr tail: ${browser.stderrTail.trim() || "(nothing)"}`,
  );
}

const cdp = { id: 0, pending: new Map(), socket: null };
function send(method, params = {}, sessionId) {
  cdp.id += 1;
  const id = cdp.id;
  return new Promise((resolve, reject) => {
    cdp.pending.set(id, { resolve, reject });
    cdp.socket.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
}

const refusals = [];
const CSP_REFUSAL = /violates the following Content Security Policy directive/i;
let document_ = null;
let loaded = false;

cdp.socket = new WebSocket(version.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  cdp.socket.addEventListener("open", resolve, { once: true });
  cdp.socket.addEventListener("error", reject, { once: true });
});
cdp.socket.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.id && cdp.pending.has(message.id)) {
    const { resolve, reject } = cdp.pending.get(message.id);
    cdp.pending.delete(message.id);
    if (message.error) reject(new Error(JSON.stringify(message.error)));
    else resolve(message.result);
    return;
  }
  if (message.method === "Page.loadEventFired") loaded = true;
  if (message.method === "Network.responseReceived" && message.params.type === "Document") {
    document_ = message.params.response;
  }
  const text =
    message.params?.entry?.text ??
    message.params?.args?.map((a) => a.value ?? "").join(" ");
  if (text && CSP_REFUSAL.test(text)) refusals.push(text);
});

const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
for (const domain of ["Page", "Runtime", "Log", "Network"]) {
  await send(`${domain}.enable`, {}, sessionId);
}
await send(
  "Page.addScriptToEvaluateOnNewDocument",
  {
    source: `window.__violations = [];
      document.addEventListener('securitypolicyviolation', (event) => window.__violations.push({
        directive: event.effectiveDirective, blockedURI: event.blockedURI, disposition: event.disposition,
      }));`,
  },
  sessionId,
);

const evaluate = async (expression) => {
  const result = await send(
    "Runtime.evaluate",
    { expression, returnByValue: true, awaitPromise: true },
    sessionId,
  );
  if (result.exceptionDetails) {
    await fail(`evaluating in the page threw: ${JSON.stringify(result.exceptionDetails)}`);
  }
  return result.result.value;
};

async function waitFor(expression, seconds = 10) {
  const deadline = Date.now() + seconds * 1000;
  for (;;) {
    if (await evaluate(expression)) return true;
    if (Date.now() > deadline) return false;
    await sleep(100);
  }
}

const where = `http://127.0.0.1:${PORT}/`;
await send("Page.navigate", { url: where }, sessionId);
for (let i = 0; i < 120 && !loaded; i += 1) await sleep(100);
if (!loaded) await fail("the page never fired a load event");

// 1. the policy on the response is the one in vercel.json
const served = Object.entries(document_?.headers ?? {}).find(
  ([key]) => key.toLowerCase() === "content-security-policy",
)?.[1];
if (served !== declared) {
  await fail(`the document response carries ${served ?? "no CSP"}, not ${policyLabel}'s ${declared}`);
}

// 2. zero violations, as the browser recorded them
const seen = JSON.parse(await evaluate("JSON.stringify(window.__violations ?? null)"));
if (!Array.isArray(seen)) await fail("the violation listener never ran, so this check saw nothing");
if (seen.length > 0 || refusals.length > 0) {
  const lines = seen.length > 0 ? seen.map((v) => `${v.directive} ${v.blockedURI}`) : refusals;
  for (const violation of lines) console.error(`  refused: ${violation}`);
  await fail(
    `the page's own policy refuses it: ${seen.length} securitypolicyviolation event(s), ` +
      `${refusals.length} console refusal(s), on ${where}`,
  );
}

// 3. the page may reach its own origin
const reachable = await evaluate(
  `fetch(${JSON.stringify(where)}, { method: 'HEAD' }).then(() => true, () => false)`,
);
if (!reachable) {
  await fail(
    "a same-origin request was refused: connect-src does not permit the origin the Analytics and " +
      "Speed Insights components report to",
  );
}

// 3b. a cross-origin request is refused (see 3 above). `connect-src` is decided only here: the model in
// check-csp.py has no markup fetch to decide, so a policy permitting egress would pass it
// clean. The page's own server under its other loopback name is a real second origin that
// would answer absent the policy, so a landed request is the policy permitting egress and
// not a name that resolves nowhere.
const crossOrigin = `http://localhost:${PORT}/`;
const crossReachable = await evaluate(
  `fetch(${JSON.stringify(crossOrigin)}, { method: 'HEAD' }).then(() => true, () => false)`,
);
if (crossReachable) {
  await failWithPage(
    "a cross-origin request landed: connect-src permits egress to another origin, which " +
      "the shipped policy ('self' only) must refuse",
  );
}
const crossViolations = JSON.parse(await evaluate("JSON.stringify(window.__violations ?? null)"));
if (!Array.isArray(crossViolations) || crossViolations.length === 0) {
  await fail(
    "a cross-origin request was refused without a securitypolicyviolation event: the " +
      "refusal is not the policy deciding it",
  );
}
// 4. the inline bootstrap ran, so the page's scripts executed
const nextF = await evaluate("typeof window.__next_f");
if (nextF !== "object") {
  await fail(`window.__next_f is ${nextF}, not an object: the bootstrap never ran`);
}
const scriptCounts = JSON.parse(
  await evaluate(`JSON.stringify({
    scripts: document.scripts.length,
    external: [...document.scripts].filter((s) => s.src).length,
    inline: [...document.scripts].filter((s) => !s.src).length,
  })`),
);

// 5. the page's own fonts arrived and resolve
const fontsSettled = await waitFor("[...document.fonts].every((face) => face.status !== 'loading')", 10);
if (!fontsSettled) await fail("the page's font faces never finished loading");
const fonts = JSON.parse(
  await evaluate(`JSON.stringify({
    geist: document.fonts.check('16px Geist', 'Selvage'),
    mono: document.fonts.check('16px "JetBrains Mono"', 'selvage/2'),
    loaded: [...document.fonts]
      .filter((face) => face.status === 'loaded')
      .map((face) => face.family.replace(/["']/g, '')),
    body: getComputedStyle(document.body).fontFamily,
  })`),
);
for (const family of ["Geist", "JetBrains Mono"]) {
  if (!fonts.loaded.includes(family)) {
    await fail(`${family} never loaded: the stylesheet's face for it was refused or has no glyph file`);
  }
}
if (!fonts.geist) {
  await fail("Geist does not resolve on the page: the glyph file was refused or never loaded");
}
if (!fonts.mono) {
  await fail('JetBrains Mono does not resolve on the page: the glyph file was refused or never loaded');
}
if (!/^["']?Geist["']?(\s*,|$)/.test(fonts.body)) {
  await fail(`the body's computed font family is ${fonts.body}, not Geist`);
}

console.log(`check-csp-browser: ${version.Browser}, headless, ${where} served from the build with
  the headers out of ${policyLabel} (a proxy; next start does not apply them)
  policy     : ${served}
  scripts    : ${scriptCounts.scripts} (${scriptCounts.external} external, ${scriptCounts.inline} inline), window.__next_f is an object
  fonts      : Geist and JetBrains Mono loaded and resolve, the body's family is ${fonts.body}
  violations : 0 securitypolicyviolation events, 0 console refusals from the page itself; 1 expected refusal of the synthetic cross-origin fetch
This is a browser, not a model: what it cannot see is the deployed response headers, because
only the host applies them, and what it sees that the model cannot is the fonts themselves.`);

process.exit(stopAll() ? 0 : 74);
