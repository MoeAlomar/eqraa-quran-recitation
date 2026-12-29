// Measure the browser check in Edge. Start serve.py first, then:
//     node browser_check/measure.js recordings/fast scores_browser [threads]
// Saves the browser's scores, so compare_scores.py can compare them with Python's.
import { chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [wavs, out, threads = "1"] = process.argv.slice(2), TIMES = 5;
const URL_ = `http://localhost:8765/?threads=${threads}`;
const median = a => [...a].sort((x, y) => x - y)[a.length >> 1];
const range = a => `median ${median(a).toFixed(1)} (${Math.min(...a).toFixed(1)} to ${Math.max(...a).toFixed(1)})`;
const files = fs.readdirSync(wavs).filter(f => f.endsWith(".wav")).sort().map(f => path.resolve(wavs, f));

function npy(rows, cols, bytes) {
  let head = `{'descr': '<f4', 'fortran_order': False, 'shape': (${rows}, ${cols}), }`;
  head += " ".repeat(63 - (10 + head.length) % 64) + "\n";
  return Buffer.concat([Buffer.from([0x93, 78, 85, 77, 80, 89, 1, 0, head.length & 255, head.length >> 8]), Buffer.from(head), bytes]);
}
async function open(profile) {
  const context = await chromium.launchPersistentContext(profile, { channel: "msedge", headless: true });
  const page = context.pages()[0], seen = [];
  context.on("request", r => seen.push(r));
  page.on("websocket", w => seen.push(w));
  await page.goto(URL_);
  await page.waitForFunction(() => window.loadMs || window.failed, null, { timeout: 120000 });
  const failed = await page.evaluate(() => window.failed);
  if (failed) throw new Error(failed);
  let bytes = 0;
  for (const r of seen) {
    const s = await r.sizes().catch(() => null), reply = await r.response();
    if (reply && s && !(await reply.fromServiceWorker())) bytes += s.responseBodySize + s.responseHeadersSize;
  }
  return { context, page, seen, bytes, loadMs: await page.evaluate(() => window.loadMs) };
}
async function recite(page, list) {
  await page.evaluate(() => window.results.clear());
  await page.setInputFiles("#files", list);
  await page.waitForFunction(n => window.results.size === n && !document.getElementById("files").disabled, list.length, { timeout: 600000 });
  return page.evaluate(() => [...window.results].map(([name, r]) => [name, r.msPerSecond]));
}

const first = [], again = [], got = [], gotAgain = [];
let b;
for (let i = 0; i < TIMES; i++) {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "eqraa-"));
  b = await open(profile); first.push(b.loadMs); got.push(b.bytes / 1e6);
  await b.context.close();
  b = await open(profile); again.push(b.loadMs); gotAgain.push(b.bytes / 1e6);
  if (i < TIMES - 1) { await b.context.close(); fs.rmSync(profile, { recursive: true, force: true }); }
  else b.profile = profile;
}
const { context, page, seen } = b;
console.log(`Edge ${await page.evaluate(async () => (await navigator.userAgentData.getHighEntropyValues(["uaFullVersion"])).uaFullVersion)}, ${os.cpus()[0].model.trim()}, ${threads} thread(s), ${files.length} clips`);
console.log(`MB downloaded, first visit:  ${range(got)}`);
console.log(`MB downloaded, second visit: ${range(gotAgain)}`);
console.log(`ms to load, first visit (from this computer, not the internet): ${range(first)}`);
console.log(`ms to load, second visit: ${range(again)}`);

// Everything after this point happens with the model loaded, so nothing may be requested.
const before = seen.length, speeds = [];
for (let i = 0; i < TIMES; i++) speeds.push(median((await recite(page, files)).map(r => r[1])));
console.log(`ms of computing per second of audio, median clip, ${TIMES} rounds: ${range(speeds)}`);
console.log(`requests after loading: ${seen.length - before}`);

fs.mkdirSync(out, { recursive: true });
for (const f of files) {
  const name = path.basename(f), [frames, data] = await page.evaluate(n => {
    const r = window.results.get(n), u = new Uint8Array(r.scores.buffer);
    let s = ""; for (const x of u) s += String.fromCharCode(x);
    return [r.frames, btoa(s)];
  }, name);
  const bytes = Buffer.from(data, "base64");
  fs.writeFileSync(path.join(out, name.replace(".wav", ".npy")), npy(frames, bytes.length / 4 / frames, bytes));
}

// Would the browser really refuse? Try to send something, in four ways.
const count = seen.length;
const tried = await page.evaluate(async () => {
  const t = {};
  t.fetch = await fetch("/leak-fetch").then(() => "SENT", () => "refused");
  t.elsewhere = await fetch("https://example.com/leak", { mode: "no-cors" }).then(() => "SENT", () => "refused");
  t.image = await new Promise(r => { const i = new Image(); i.onload = () => r("SENT"); i.onerror = () => r("refused"); i.src = "/leak-image"; });
  t.socket = await new Promise(r => { try { const w = new WebSocket("ws://localhost:8765/leak-ws"); w.onopen = () => r("SENT"); w.onerror = () => r("refused"); } catch { r("refused"); } });
  return t;
});
console.log(`trying to send on purpose: ${JSON.stringify(tried)}`);

const memory = await page.evaluate(() => performance.measureUserAgentSpecificMemory().then(m => m.bytes / 1e6, e => String(e)));
console.log(`memory the browser reports for the page, after ${TIMES} rounds: ${memory} MB`);
const session = await context.browser()?.newBrowserCDPSession() ?? await context.newCDPSession(page);
const processes = await session.send("SystemInfo.getProcessInfo").then(r => r.processInfo, () => []);
const pids = processes.filter(p => p.type === "renderer").map(p => p.id);
if (pids.length && process.platform === "win32")
  console.log("peak memory of each page process, MB: " + execFileSync("powershell", ["-NoProfile", "-Command",
    `Get-Process -Id ${pids.join(",")} | ForEach-Object { [math]::Round($_.PeakWorkingSet64/1e6) }`]).toString().trim().split(/\s+/).join(", "));
await context.close();
fs.rmSync(b.profile, { recursive: true, force: true });
