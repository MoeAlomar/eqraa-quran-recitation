// Test manar.html with a stand-in for the model and a made-up microphone: node app/test_manar.cjs [folder for screenshots]
const { chromium } = require("playwright");
const assert = require("node:assert/strict"), fs = require("node:fs"), path = require("node:path");
const ROOT = path.join(__dirname, ".."), app = f => fs.readFileSync(path.join(__dirname, f));
const files = { "/manar.html": app("manar.html"), "/manar.js": app("manar.js"), "/index.html": app("index.html"), "/follow.js": app("follow.js"),
  "/tajweed.js": app("tajweed.js"), "/ayat.json": app("ayat.json"), "/recorder.js": fs.readFileSync(path.join(ROOT, "swap_test/recorder.js")),
  "/engine.js": "export async function load() {} export async function listen() { return { text: parent.heard ?? '', frames: 1 }; } export const readWav = x => x;" +
    "export const resampler = () => x => x; export const listener = () => ({ async push() {}, close() {} });" };
const type = p => p.endsWith(".js") ? "text/javascript" : p.endsWith(".json") ? "application/json" : "text/html";
const suras = JSON.parse(app("ayat.json")), ayah = p => suras.find(s => s.number === p.sura).ayat[p.aya - 1];

(async () => {
  const { PLAN, planned, score, totals } = await import("data:text/javascript," + encodeURIComponent(app("manar.js")));
  // The plan is the one in the test sheet
  const n = t => PLAN.filter(p => p.type === t).length, size = p => ayah(p).text.split(" ").length;
  assert.deepEqual(["correct", "letter", "vowel", "word", "tajweed"].map(n), [8, 4, 4, 4, 4]);
  assert.equal(PLAN.reduce((s, p) => s + size(p), 0), 93);
  const letters = { ش: 0, ح: 0, ص: 0, ق: 0, س: 0, ع: 0, ب: 0 };
  for (const p of PLAN) {
    const w = planned(p, size(p)), a = ayah(p), named = p.todo.match(/(?:instead of|on) ([ء-ي])$/)?.[1];
    assert.ok(w.every(x => x >= 0 && x < size(p)));
    if (named) { letters[named]++; assert.equal([...a.want].filter((c, k) => c === named && a.word[k] === w[0]).length, 1, p.todo); }
    if (p.type === "vowel") { const from = { damma: "\u064f", fatha: "\u064e" }[p.todo.match(/of (\w+) on/)[1]];
      assert.equal(a.vowels[[...a.want].findIndex((c, k) => c === named && a.word[k] === w[0])], from, p.todo); }
    if (p.type === "tajweed") assert.ok(a.rules.some(r => w.includes(r[2])), p.todo);
  }
  // Counting
  const letter = PLAN[1], rule = PLAN[11];
  assert.deepEqual(score(letter, 5, { red: [4, 0] }), { caught: true, false: 1 });
  assert.deepEqual(score(letter, 5, { red: [], notes: [4, 1], added: [2] }), { caught: false, false: 1 });
  assert.deepEqual(score(rule, 4, { red: [], notes: [3, 0] }), { caught: true, false: 0 });
  const all = totals(PLAN.map(p => ({ count: size(p), eqraa: { red: planned(p, size(p)) }, manar: { red: [] } })));
  assert.deepEqual([all.mistakes, all.tajweed, all.right, all.eqraa.mistakes, all.eqraa.false, all.manar.mistakes], [12, 4, 75, 12, 0, 0]);

  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH || undefined, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
  const page = await (await browser.newContext({ viewport: { width: 900, height: 800 }, acceptDownloads: true })).newPage();
  const picture = async name => { if (process.argv[2]) await page.screenshot({ path: path.join(process.argv[2], name), fullPage: true }); };
  page.on("pageerror", e => { console.error(e); process.exitCode = 1; });
  await page.route("http://localhost/**", r => {
    const p = new URL(r.request().url()).pathname, font = p.startsWith("/fonts/") && path.join(ROOT, "fast_test", p);
    const body = files[p] ?? (font && fs.existsSync(font) ? fs.readFileSync(font) : null);
    return body ? r.fulfill({ body, contentType: font ? "font/woff2" : type(p) }) : r.fulfill({ status: 404 });
  });
  const ready = () => page.waitForFunction(() => window.manar);
  // Eqraa hears the ayah as it is, or another letter in the planned word
  const recite = async (p, wrong) => {
    const a = ayah(p), at = planned(p, size(p))[0];
    await page.evaluate(h => { window.heard = h; }, [...a.want].map((c, k) => (wrong && k === a.word.lastIndexOf(at) ? "ز" : c) + a.vowels[k]).join(""));
    await page.click("#rec");
    await page.waitForSelector("#rec.on");
    await page.waitForTimeout(1300);           // the made-up microphone beeps once a second
    await page.click("#rec");
    await page.waitForSelector("#mark:not([hidden])");
  };
  await page.goto("http://localhost/manar.html");
  await ready();
  await picture("start.png");
  await page.click("#go");
  await recite(PLAN[0]);
  assert.ok(await page.isHidden("#both"));                       // Eqraa's answer waits for Manar's
  await page.click("#manar button >> nth=1");
  await page.click("#save");
  await page.waitForSelector("#both:not([hidden])");
  assert.equal(await page.textContent("#sum"), "No false marks.");
  await page.click("#next");
  await picture("ask.png");
  await recite(PLAN[1], true);
  await page.click("#again");                                    // nothing is kept
  assert.equal((await page.evaluate(() => JSON.parse(localStorage["eqraa-manar-1"]))).length, 1);
  await recite(PLAN[1], true);
  await picture("mark.png");
  await page.click("#save");
  await page.waitForSelector("#both:not([hidden])");
  assert.deepEqual(await page.evaluate(() => JSON.parse(localStorage["eqraa-manar-1"]).map(r => r.takes)), [1, 2]);
  assert.match(await page.textContent("#sum"), /caught the planned mistake. No false/);
  await picture("both.png");
  await page.reload();                                           // the answers are still there
  await ready();
  assert.equal(await page.textContent("#go"), "Continue");
  await page.click("#go");
  assert.match(await page.textContent("#where"), /^Ayah 3 of 24/);
  await recite(PLAN[2]);
  await page.check("#none");
  await page.click("#save");
  await page.waitForSelector("#both:not([hidden])");
  // The rest is filled in, except the last ayah
  await page.evaluate(sizes => { const k = "eqraa-manar-1", r = JSON.parse(localStorage[k]);
    for (let n = 3; n < 23; n++) r[n] = { count: sizes[n], eqraa: { red: [], notes: [], added: [] }, manar: { red: [] } }; localStorage[k] = JSON.stringify(r); }, PLAN.map(size));
  await page.reload();
  await ready();
  await page.click("#go");
  await recite(PLAN[23]);
  await page.click("#save");
  await page.click("#next");
  const cells = await page.$$eval("#totals tr", r => r.map(x => [...x.children].map(c => c.textContent)));
  assert.deepEqual(cells[1], ["Mistakes caught", "1 of 11", "0 of 11"]);
  assert.deepEqual(cells[5], ["Right words marked as wrong", `0 of ${75 - size(PLAN[2]) + 1}`, `1 of ${75 - size(PLAN[2]) + 1}`]);
  assert.match(await page.textContent("#left"), /no answer for 1 ayat/);
  await picture("end.png");
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#zip")]);
  const bytes = fs.readFileSync(await download.path());
  for (const name of ["results.json", "01_97_1.wav", "24_96_1.wav"]) assert.ok(bytes.includes(name), name);
  await page.setViewportSize({ width: 390, height: 800 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "too wide");
  await page.click("#wipe"); await page.click("#wipe");
  await page.waitForFunction(() => localStorage["eqraa-manar-1"] === undefined && window.manar);
  await browser.close();
  console.log(process.exitCode ? "failed" : "ok");
})().catch(e => { console.error(e); process.exit(1); });
