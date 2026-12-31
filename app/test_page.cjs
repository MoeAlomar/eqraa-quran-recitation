// Test index.html with a stand-in for the model: node app/test_page.cjs [screenshot.png]
const { chromium } = require("playwright");
const assert = require("node:assert/strict"), fs = require("node:fs"), path = require("node:path");
const ROOT = path.join(__dirname, ".."), app = f => fs.readFileSync(path.join(__dirname, f));
const files = { "/": app("index.html"), "/follow.js": app("follow.js"), "/tajweed.js": app("tajweed.js"), "/ayat.json": app("ayat.json"),
  "/recorder.js": fs.readFileSync(path.join(ROOT, "swap_test/recorder.js")),
  "/engine.js": "export async function load() { await window.gate; } export async function listen() { window.listened = (window.listened || 0) + 1; return { text: window.heard ?? '', frames: 1 }; } export const readWav = x => x;" +
    "export const resampler = () => x => x; export const listener = () => ({ async push(x) { window.pushed = (window.pushed || 0) + x.length; await window.hold; if (window.slow) { window.slow = 0; window.broke = true; throw new Error('test'); } return { text: window.heard ?? '', still: window.still ?? 0 }; }, close() { window.earClosed = true; }," +
    "async end() { window.earEnded = true; return { text: window.heard ?? '', frames: 1 }; } });" };
const type = p => p.endsWith(".js") ? "text/javascript" : p.endsWith(".json") ? "application/json" : "text/html";

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH || undefined,
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] });
  const elsewhere = [];                       // requests to other servers
  const open = async start => {
    const page = await (await browser.newContext({ viewport: { width: 360, height: 760 }, deviceScaleFactor: 2 })).newPage();
    await page.context().grantPermissions(["microphone"]);
    page.on("pageerror", e => { console.error(e); process.exitCode = 1; });
    await page.route("**/*", r => {
      if (new URL(r.request().url()).host !== "localhost") elsewhere.push(r.request().url());
      const p = new URL(r.request().url()).pathname, font = p.startsWith("/fonts/") && path.join(ROOT, "fast_test", p);
      const body = files[p] ?? (font && fs.existsSync(font) ? fs.readFileSync(font) : null);
      return body ? r.fulfill({ body, contentType: font ? "font/woff2" : type(p) }) : r.fulfill({ status: 404 });
    });
    if (start) await page.addInitScript(start);
    await page.goto("http://localhost/");
    return page;
  };
  const page = await open();
  await page.waitForFunction(() => window.eqraa?.ready);
  // Al-Fil 105:1. The sounds come from ayat.json, and one of them is changed.
  const recite = change => page.evaluate(async change => {
    const s = 105;
    eqraa.pick(s, 1);
    const suras = window.suras, ayah = suras.find(x => x.number === s).ayat[0];
    const said = [...ayah.want].map((c, k) => [c, ayah.vowels[k]]);
    if (change === "vowel") { const k = said.findIndex(x => x[1] === "\u064e"); said[k][1] = "\u0650"; }
    if (change === "letter") said[said.length - 1][0] = "ر";
    if (change === "extra") said.splice(ayah.word.lastIndexOf(1) + 1, 0, ["ه", ""]);
    window.heard = said.flat().join("");
    eqraa.show(await eqraa.check());
  }, change);
  await page.evaluate(d => { window.suras = d; }, JSON.parse(app("ayat.json")));
  const red = () => page.$$eval("#text .wrong", x => x.length);
  await recite("");
  assert.equal(await red(), 0);
  assert.equal(await page.textContent("#result"), "لم ألحظ خطأ.");
  for (const [change, says] of [["vowel", /سمعت كسرة بدل الفتحة على حرف/], ["letter", /سمعت ر بدل ل/], ["extra", /سمعت زيادة: ه/]]) {
    await recite(change);
    assert.equal(await red(), 1, change);
    await page.click("#text .wrong");
    assert.match(await page.textContent("#why"), says);
    if (change === "vowel" && process.argv[2]) await page.screenshot({ path: process.argv[2], fullPage: true });
  }
  // While reciting: a finished word gets its colour, and the final marks come at the end.
  const during = (count, change, still = 0) => page.evaluate(async ([count, change, still]) => {
    const ayah = window.suras.find(x => x.number === 105).ayat[0];
    if (!window.ear) { eqraa.pick(105, 1); window.ear = eqraa.liveColours(16000); }
    window.heard = [...ayah.want].slice(0, count).map((c, k) => (k === change ? "ز" : c) + ayah.vowels[k]).join("");
    window.still = still;
    window.ear.hear(new Float32Array(8320));
    await new Promise(r => setTimeout(r, 50));
    return [...document.querySelectorAll("#text .w")].map(e => e.classList.contains("good") ? "g" : e.classList.contains("wrong") ? "r" : "-").join("");
  }, [count, change, still]);
  const ayah = JSON.parse(app("ayat.json")).find(x => x.number === 105).ayat[0], ends = w => ayah.word.lastIndexOf(w) + 1, all = ayah.want.length;
  const total = ayah.text.split(" ").length;
  assert.equal(await during(ends(0) - 1), "-".repeat(total));
  assert.equal(await during(ends(1)), "gg".padEnd(total, "-"));
  assert.match(await during(ends(2), ends(2) - 1), /^gg-+$/);                     // wrong, but not sure yet
  assert.match(await during(ends(4), ends(2) - 1), /^ggr/);
  if (process.argv[3]) await page.screenshot({ path: process.argv[3] });
  assert.match(await during(ends(1)), /^ggr/);                                     // keeps its colour
  assert.equal(await during(all, undefined, 20), "g".repeat(total));               // corrected
  await page.evaluate(() => ear.stop());
  assert.ok(await page.evaluate(() => window.earClosed));
  await recite("letter");
  assert.equal(await page.$$eval("#text .good", x => x.length), total - 1);
  // Tajweed: only with the switch on, and never red.
  const QALQALAH = "\u0687", ikhlas = JSON.parse(app("ayat.json")).find(x => x.number === 112).ayat[0];
  const flat = [...ikhlas.want].map((c, k) => c + ikhlas.vowels[k] + (ikhlas.rules.some(r => r[0] === "madd" && r[1] === k) ? "\u0627\u0627" : "")).join("");
  for (const [heard, on, notes] of [[flat, false, 0], [flat, true, 1], [flat + QALQALAH, true, 0]]) {
    await page.setChecked("#tajweed", on);
    await page.evaluate(async h => { eqraa.pick(112, 1); window.heard = h; eqraa.show(await eqraa.check()); }, heard);
    assert.equal(await red(), 0);
    assert.equal(await page.$$eval("#text .note", x => x.length), notes);
    if (notes) {
      await page.click("#text .note");
      assert.match(await page.textContent("#why"), /لم أسمع القلقلة على حرف د/);
      if (process.argv[4]) await page.screenshot({ path: process.argv[4], fullPage: true });
    }
  }
  await page.setChecked("#tajweed", true);
  await page.evaluate(async h => { eqraa.pick(112, 1); window.heard = h; eqraa.show(await eqraa.check()); }, flat.replace(/د[^د]*$/, "ت"));
  assert.equal(await red(), 1);
  assert.doesNotMatch(await page.textContent("#result"), /نقاط/);                  // no dots to look for
  await recite("letter");
  await page.focus("#text .wrong");
  await page.keyboard.press("Enter");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "too wide");
  await page.click("#next");
  assert.ok(await page.isHidden("#why"));
  // Someone may recite while the model still loads. window.gate stands for the loading.
  const loading = () => { window.gate = new Promise((yes, no) => { window.loaded = yes; window.fails = no; }); };
  const say = p => p.textContent("#say"), off = (p, id) => p.isDisabled(id), wait = (p, f, x) => p.waitForFunction(f, x);
  const asks = (p, url) => p.evaluate(url => fetch(url, { mode: "no-cors" }).then(() => true, () => false), url);
  const early = async () => {
    const p = await open(loading);
    await p.waitForSelector("#rec:not([disabled])");
    await p.evaluate(h => { eqraa.pick(112, 1); window.heard = h; }, flat);
    await p.click("#rec");
    await wait(p, () => document.getElementById("say").textContent === "اتلُ الآن.");
    assert.deepEqual([await asks(p, "http://elsewhere.test/"), await asks(p, "/ayat.json")], [false, true]);
    await p.waitForTimeout(700);
    return p;
  };
  const stop = async p => {                   // the model isn't there yet, but the recording is
    await p.click("#rec");
    await p.waitForSelector("#extra:not([hidden])");
    assert.equal(await say(p), "أراجع تلاوتك…");
    assert.ok(await p.evaluate(() => !window.pushed && !eqraa.ready && document.getElementById("play").src.startsWith("blob:") && document.getElementById("save").download === "eqraa_112_1-1.wav"));
    for (const id of ["#rec", "#sura", "#from", "#to", "#back", "#next"]) assert.ok(await off(p, id), id);
  };
  const failed = async p => {
    await wait(p, () => document.getElementById("say").textContent === "لم يعمل النموذج: test");
    assert.ok(await off(p, "#rec"));
    assert.equal(await asks(p, "/ayat.json"), false);
  };
  let p = await early();
  await stop(p);
  await p.evaluate(() => loaded());
  await p.waitForSelector("#result:not([hidden])");
  assert.equal(await p.textContent("#result"), "لم ألحظ خطأ.");
  assert.ok(await p.isVisible("#extra") && !await off(p, "#rec") && !await off(p, "#sura"));
  assert.ok(await p.evaluate(() => window.pushed > 8000 && window.earEnded && window.listened === 1));    // 1: the warm-up. All the sound was heard live
  assert.equal(await say(p), "");
  assert.equal(await asks(p, "/ayat.json"), false);                                 // now also its own server
  // The colours catch up, also when far more than 5 seconds waited. A device that falls further behind still gives up.
  p = await open(loading);
  await p.waitForSelector("#rec:not([disabled])");
  await p.evaluate(h => { eqraa.pick(112, 1); window.heard = h; window.still = 20; window.ear = eqraa.liveColours(16000); for (let k = 0; k < 40; k++) ear.hear(new Float32Array(8320)); }, flat);
  await p.waitForTimeout(100);
  assert.equal(await p.evaluate(() => window.pushed), undefined);
  await p.evaluate(() => loaded());
  await wait(p, () => window.pushed === 40 * 8320);
  assert.equal(await p.$$eval("#text .good", x => x.length), ikhlas.text.split(" ").length);
  assert.equal(await say(p), "اختر الآيات ثم ابدأ. لا داعي للبسملة.");
  await p.evaluate(() => { window.hold = new Promise(r => { window.letGo = r; }); for (let k = 0; k < 12; k++) ear.hear(new Float32Array(8320)); letGo(); });
  await wait(p, () => document.getElementById("say").textContent.startsWith("هذا الجهاز بطيء"));
  assert.equal(await p.evaluate(() => ear.finish()), null);
  // The model doesn't load: while reciting, and while waiting for the marks. The recording stays.
  p = await early();
  await p.evaluate(() => fails(new Error("test")));
  await wait(p, () => document.getElementById("say").textContent === "لم يعمل النموذج: test");
  await p.click("#rec");
  await p.waitForSelector("#extra:not([hidden])");
  await failed(p);
  p = await early();
  await stop(p);
  await p.evaluate(() => fails(new Error("test")));
  await failed(p);
  assert.ok(await p.isVisible("#extra"));
  await p.click("#next");                     // another ayah doesn't take the recording away, and leaving asks first
  assert.ok(await p.isVisible("#extra") && await p.evaluate(() => document.getElementById("play").src.startsWith("blob:")));
  const leaving = p => p.evaluate(() => !dispatchEvent(new Event("beforeunload", { cancelable: true })));
  assert.ok(await leaving(p));
  // A long wait after stopping shows how far it is.
  p = await open(loading);
  await p.waitForSelector("#rec:not([disabled])");
  assert.equal(await leaving(p), false);
  await p.evaluate(h => { eqraa.pick(112, 1); window.heard = h; window.seen = []; new MutationObserver(() => seen.push(document.getElementById("say").textContent)).observe(document.getElementById("say"), { childList: true });
    const ear = eqraa.liveColours(16000); for (let k = 0; k < 20; k++) ear.hear(new Float32Array(8320)); window.end = ear.finish(); loaded(); }, flat);
  assert.ok(await p.evaluate(() => end));
  assert.deepEqual(await p.evaluate(() => seen.filter(t => t.includes("٪")).length > 5 && [seen.find(t => t.includes("٪")), seen.findLast(t => t.includes("٪"))]), ["أراجع تلاوتك… ٥٪", "أراجع تلاوتك… ١٠٠٪"]);
  assert.equal(await leaving(p), false);
  // The microphone is refused while loading: the message stays, and one can try again.
  p = await open(() => { window.gate = new Promise(r => { window.loaded = r; }); navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("", "NotAllowedError"); }; });
  await p.click("#rec");
  await wait(p, () => document.getElementById("say").textContent.startsWith("اسمح للصفحة"));
  await p.evaluate(() => loaded());
  await wait(p, () => window.eqraa.ready);
  assert.match(await say(p), /^اسمح للصفحة/);
  assert.ok(!await off(p, "#rec") && !await off(p, "#sura"));
  assert.deepEqual(elsewhere, []);
  // With the button and the browser's pretend microphone: at the end the model doesn't listen to the recording again.
  const button = () => page.evaluate(() => document.getElementById("rec").textContent);
  const record = async late => {
    await page.evaluate(() => { eqraa.pick(112, 1); window.listened = 0; window.earEnded = window.earClosed = false; });
    await page.click("#rec");
    await page.waitForFunction(() => document.getElementById("say").textContent === "اتلُ الآن.");
    if (late) await page.evaluate(() => { window.slow = 1; });
    await page.waitForTimeout(late ? 900 : 700);
    await page.click("#rec");
    await page.waitForFunction(() => document.getElementById("rec").textContent === "ابدأ التلاوة" && !document.getElementById("extra").hidden);
    return page.evaluate(() => ({ listened: window.listened, ended: window.earEnded, closed: window.earClosed, broke: !!window.broke }));
  };
  await page.setChecked("#tajweed", false);
  await page.evaluate(h => { window.heard = h; window.still = 0; }, flat);
  assert.equal(await button(), "ابدأ التلاوة");
  assert.deepEqual(await record(false), { listened: 0, ended: true, closed: false, broke: false });
  assert.equal(await page.textContent("#result"), "لم ألحظ خطأ.");
  // If live listening breaks, the recording is checked instead.
  assert.deepEqual(await record(true), { listened: 1, ended: false, closed: true, broke: true });
  assert.equal(await page.textContent("#result"), "لم ألحظ خطأ.");
  await browser.close();
  console.log(process.exitCode ? "failed" : "ok");
})().catch(e => { console.error(e); process.exit(1); });
