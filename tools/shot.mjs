// Node 22+ and a local Chromium executable. All output images use the supplied prefix.
// node tools/shot.mjs URL output-prefix [width] [height] [top | y:123 | CSS selector ...]
import { spawn } from "node:child_process";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { checkExhibit } from "./check-viewer.mjs";

const [url, output, width = "1440", height = "900", ...targets] = process.argv.slice(2);
if (!url || !output) throw new Error("Expected URL and output prefix");
const chrome = process.env.CHROME || join(process.env.HOME, ".cache/ms-playwright",
  "chromium_headless_shell-1228/chrome-headless-shell-linux64/chrome-headless-shell");
const profile = await mkdtemp(join(tmpdir(), "a10-chrome-"));
const child = spawn(chrome, [
  "--headless", "--no-sandbox", "--no-first-run", "--disable-dev-shm-usage", "--hide-scrollbars",
  "--remote-debugging-port=0", "--user-data-dir=" + profile,
  ...(process.env.EXTRA_FLAGS || "").split(/\s+/).filter(Boolean), "about:blank",
], { stdio: ["ignore", "ignore", "inherit"] });
let launchError;
child.on("error", error => { launchError = error; });
let socket;
let nextId = 0;
const pending = new Map();
const failures = [];
const origin = new URL(url).origin;
let ending = false;
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++nextId;
  const timer = setTimeout(() => { pending.delete(id); reject(new Error(method + " timed out")); }, 60000);
  pending.set(id, {resolve, reject, timer});
  socket.send(JSON.stringify({id, method, params}));
});
async function evaluate(expression) {
  const r = await send("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function until(test, message) {
  const deadline = Date.now() + 90000;
  while (Date.now() < deadline) {
    if (await evaluate(test)) return;
    if (failures.length) throw new Error(failures.join("\n"));
    await delay(200);
  }
  throw new Error(message + " (" + await evaluate('document.querySelector("#viewer-app")?.innerText?.slice(0,300)') + ")");
}
async function capture(name) {
  const {data} = await send("Page.captureScreenshot", {format: "png"});
  const path = output + "_" + name + ".png";
  await writeFile(path, Buffer.from(data, "base64"));
  console.log(path);
}

try {
  await mkdir(dirname(output), { recursive: true });
  let target;
  for (let i = 0; !target && i < 100; i++) {
    if (launchError) throw launchError;
    if (child.exitCode !== null || child.signalCode) throw new Error("Chromium exited during launch");
    try {
      const [port] = (await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n");
      target = (await (await fetch("http://127.0.0.1:" + port + "/json/list")).json()).find(t => t.type === "page");
    } catch { await delay(100); }
  }
  if (!target) throw new Error("Chromium did not expose a page");
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((ok, fail) => { socket.onopen = ok; socket.onerror = fail; });
  socket.onmessage = ({data}) => {
    const m = JSON.parse(data);
    if (m.id) {
      const p = pending.get(m.id);
      if (!p) return;
      clearTimeout(p.timer);
      pending.delete(m.id);
      if (m.error) p.reject(new Error(m.error.message)); else p.resolve(m.result);
      return;
    }
    if (ending) return;
    const p = m.params;
    if (m.method === "Runtime.exceptionThrown") failures.push(p.exceptionDetails.exception?.description || p.exceptionDetails.text);
    if (m.method === "Runtime.consoleAPICalled" && p.type === "error") failures.push(p.args.map(a => a.value ?? a.description).join(" "));
    if (m.method === "Network.responseReceived" && p.response.status >= 400) failures.push(p.response.status + " " + p.response.url);
    if (m.method === "Network.loadingFailed" && !p.canceled) failures.push(p.errorText);
    if (m.method === "Network.requestWillBeSent" && /^https?:/.test(p.request.url) && new URL(p.request.url).origin !== origin) failures.push("External request " + p.request.url);
  };
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", {width: +width, height: +height, deviceScaleFactor: 1, mobile: +width < 600});
  if (process.env.CHECK_VIEWER) {
    await send("Emulation.setEmulatedMedia", {features: [{name:"prefers-reduced-motion",value:"reduce"}]});
  }
  await send("Page.navigate", {url});
  await until('document.querySelector("#tt.ready") && document.fonts.status === "loaded"', "Turntable failed to start");
  for (const [i, t] of (targets.length ? targets : ["top"]).entries()) {
    if (t === "top") await evaluate("scrollTo({top:0,behavior:'instant'})");
    else if (/^y:\d+$/.test(t)) await evaluate("scrollTo({top:" + Number(t.slice(2)) + ",behavior:'instant'})");
    else await evaluate("document.querySelector(" + JSON.stringify(t) + ").scrollIntoView({behavior:'instant'})");
    if (t === "#inspect" || t === "#viewer-app") await until('document.querySelector("#viewer-app")?.dataset.state === "ready"', "3D model failed to load");
    await delay(650);
    await capture(i + "_" + t.replace(/[^a-z0-9]/gi, ""));
  }
  if (process.env.CHECK_VIEWER) await checkExhibit({evaluate, until, capture});
  if (failures.length) throw new Error(failures.join("\n"));
} finally {
  ending = true;
  socket?.close();
  child.kill("SIGKILL");
  await rm(profile, {recursive: true, force: true, maxRetries: 4, retryDelay: 150});
}
