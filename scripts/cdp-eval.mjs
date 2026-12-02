#!/usr/bin/env node
/**
 * Run a JavaScript snippet in a page through headless Chrome (DevTools
 * Protocol) and print what it returns as JSON. For measuring the live site's
 * behaviour (scroll states, computed styles) next to the rebuilt one.
 *
 * Usage: node scripts/cdp-eval.mjs <url> <width> <snippet.js> [height=844]
 * In the snippet, `await __cdp("Input.dispatchMouseEvent", {...})` sends any DevTools command.
 * The snippet is the body of an async function; `return` the value to print.
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [url, widthArg, snippetFile, heightArg] = process.argv.slice(2);
if (!url || !widthArg || !snippetFile) {
  console.error("usage: node scripts/cdp-eval.mjs <url> <width> <snippet.js> [height]");
  process.exit(1);
}
const width = Number(widthArg);
const height = Number(heightArg || 844);
const mobile = width < 600;
const CHROME = process.env.CHROME || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const port = 9300 + Math.floor(Math.random() * 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "cdp-"));
const chrome = spawn(CHROME, [
  "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--hide-scrollbars", "--no-first-run", "--disable-gpu", "--mute-audio", "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
for (let i = 0; i < 60 && !target; i++) {
  try {
    target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page");
  } catch {}
  if (!target) await sleep(250);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  // window.__cdp(method, params) in the snippet: any DevTools command (real mouse moves/clicks, keys).
  if (msg.method === "Runtime.bindingCalled" && msg.params.name === "__cdpCall") {
    const { id: callId, method, params } = JSON.parse(msg.params.payload);
    send(method, params).then(
      (r) => send("Runtime.evaluate", { expression: `window.__cdpDone(${callId}, ${JSON.stringify(JSON.stringify(r ?? {}))})` }),
      (e) => send("Runtime.evaluate", { expression: `window.__cdpDone(${callId}, ${JSON.stringify(JSON.stringify({ error: String(e) }))})` })
    );
  }
};
const send = (method, params = {}) =>
  new Promise((resolve, reject) => {
    const i = ++id;
    pending.set(i, (msg) => (msg.error ? reject(new Error(method + ": " + JSON.stringify(msg.error))) : resolve(msg.result)));
    ws.send(JSON.stringify({ id: i, method, params }));
  });
try {
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
  if (mobile) await send("Emulation.setUserAgentOverride", { userAgent: "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36" });
  await send("Runtime.enable");
  await send("Runtime.addBinding", { name: "__cdpCall" });
  await send("Page.addScriptToEvaluateOnNewDocument", {
    source: `(() => { let n = 0; const pend = {}; window.__cdp = (method, params) => new Promise((r) => { const id = ++n; pend[id] = r; window.__cdpCall(JSON.stringify({ id, method, params })); }); window.__cdpDone = (id, json) => { pend[id](JSON.parse(json)); delete pend[id]; }; })();`,
  });
  await send("Page.addScriptToEvaluateOnNewDocument", {
    source: `(() => { const si = window.setInterval, st = window.setTimeout; window.setInterval = (fn, ms, ...a) => (ms >= 5000 ? 0 : si(fn, ms, ...a)); window.setTimeout = (fn, ms, ...a) => (ms >= 5000 ? 0 : st(fn, ms, ...a)); })();`,
  });
  await send("Page.navigate", { url });
  await sleep(4000);
  const code = fs.readFileSync(snippetFile, "utf8");
  const r = await send("Runtime.evaluate", { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 600));
  console.log(JSON.stringify(r.result.value));
} finally {
  ws.close();
  chrome.kill();
  await sleep(300);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}
