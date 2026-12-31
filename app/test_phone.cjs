// Test phone.html with a stand-in for the model, so it needs no download: node app/test_phone.cjs [screenshot.png]
const { chromium } = require("playwright");
const assert = require("node:assert/strict"), fs = require("node:fs"), path = require("node:path");
const HTML = fs.readFileSync(path.join(__dirname, "phone.html"));
const engine = body => `export async function load(n) { window.threads = n; return n; } export async function listen(x) { ${body}; window.heard = [...window.heard ?? [], x.length / 16000]; return { frames: 1 }; }
  export const listener = () => ({ async push() { await new Promise(r => setTimeout(r, 30)); }, async end() {} });`;

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH || undefined });
  const open = async body => {
    const page = await (await browser.newContext({ viewport: { width: 360, height: 700 }, deviceScaleFactor: 2 })).newPage();
    page.on("pageerror", e => { throw e; });
    await page.route("**/*", r => {
      const p = new URL(r.request().url()).pathname, headers = { "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Embedder-Policy": "require-corp" };
      if (p === "/phone.html") return r.fulfill({ body: HTML, contentType: "text/html", headers });
      if (p === "/engine.js") return r.fulfill({ body: engine(page.body), contentType: "text/javascript", headers });
      return r.fulfill({ status: 404 });
    });
    page.body = body;
    await page.goto("http://localhost/phone.html?live=3");
    return page;
  };
  const works = async () => {
    const page = await open("await new Promise(r => setTimeout(r, x.length / 1600))");      // 10 ms for each second of sound
    await page.click("#go");
    await page.waitForSelector("#copy:not([hidden])", { timeout: 50000 });
    assert.deepEqual(await page.evaluate(() => heard), [1, ...Array(8).fill(10), 60]);
    const text = await page.textContent("#rows");
    assert.match(text, /10-second recitation0\.\d s.*one-minute recitation(0\.[6-9]|1\.\d) s.*work for each 0.52 s of sound[34]\d ms.*behind the reciter at the end\d+ ms.*Memory in use.*Threads\d.*Phone/);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "too wide");
    if (process.argv[2]) await page.screenshot({ path: process.argv[2], fullPage: true });
    await page.reload();
    assert.doesNotMatch(await page.textContent("#say"), /Last time/);
  };
  const dies = async () => {                    // the phone closes the page in the middle: here, a reload
    const page = await open("if (x.length > 16000) await new Promise(() => {})");
    await page.click("#go");
    await page.waitForFunction(() => localStorage.getItem("eqraa-phone-test")?.includes("10-second"));
    await page.reload();
    assert.match(await page.textContent("#say"), /stopped while checking a 10-second recitation/);
  };
  const fails = async () => {
    const page = await open("throw new Error('no room')");
    await page.click("#go");
    await page.waitForSelector("#copy:not([hidden])");
    assert.match(await page.textContent("#say"), /no room/);
  };
  await Promise.all([works(), dies(), fails()]);
  await browser.close();
  console.log("ok");
})().catch(e => { console.error(e); process.exit(1); });
