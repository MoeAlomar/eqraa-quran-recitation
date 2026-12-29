// Use record_others.html the way volunteers would, on a phone-sized screen, with a fake microphone (a beeping sound).
//     node browser_check/test_recorder.js [folder for screenshots]
// It uses Edge. Set BROWSER_PATH to use another Chromium browser.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const page_url = new URL("../fast_test/record_others.html", import.meta.url).href, shots = process.argv[2];
const browser = await chromium.launch({ headless: true,
  ...(process.env.BROWSER_PATH ? { executablePath: process.env.BROWSER_PATH } : { channel: "msedge" }),
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
const requests = [], errors = [];
let page;
async function open(hash = "") {
  const context = await browser.newContext({ viewport: { width: 390, height: 760 }, deviceScaleFactor: 2 });
  page = await context.newPage();
  page.on("request", r => requests.push(r.url()));
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(page_url + hash);
}
const shot = name => shots && page.screenshot({ path: path.join(shots, `${name}.png`), fullPage: true });
const ready = () => page.isEnabled("#go");
// The page may say it is recording only when sound really arrives, or a quick reciter loses the first letter.
async function recording() {
  const heard = await page.waitForFunction(() => live && !busy && { sound: live.parts.some(p => p.some(x => x)) });
  assert.ok((await heard.jsonValue()).sound, "it says recording, but no sound has arrived yet");
}
async function record() {
  await page.click("#rec");
  await recording();
  await page.waitForTimeout(1200);
  await page.click("#rec");
  await page.waitForFunction(() => !live && !busy);
}
async function save() {
  const [d] = await Promise.all([page.waitForEvent("download"), page.click("#share")]);
  const zip = fs.readFileSync(await d.path()), files = {};   // not compressed, so each file is stored as it is
  for (let p = 0; zip.readUInt32LE(p) === 0x04034b50;) {
    const size = zip.readUInt32LE(p + 18), n = zip.readUInt16LE(p + 26), at = p + 30 + n;
    files[zip.toString("utf8", p + 30, at)] = zip.subarray(at, at + size);
    p = at + size;
  }
  return { name: d.suggestedFilename(), files, consent: JSON.parse(files["consent.json"]) };
}

// 1. An adult records everything, in set 3.
await open("#3");
await shot("1-consent-ar");
assert.equal(await ready(), false);
await page.check("input[value=adult]", { force: true });
await page.check("input[value='wired headset']", { force: true });
assert.equal(await ready(), false);                       // nobody has agreed yet
await page.check("#agree");
assert.equal(await ready(), true);
assert.equal(await page.isVisible("#guardianBox"), false);
await page.check("input[value=woman]", { force: true });
await page.click("#go");
await shot("2-recite-ar");
const clips = await page.evaluate(() => clips);
for (const i of clips.keys()) {
  assert.equal(await page.textContent("#text"), await page.evaluate(id => PAGE.ayat[id], clips[i].id));
  await page.click("#rec");
  await recording();
  await page.waitForTimeout(1100);
  if (i === 5) await shot("3-recording-ar");
  await page.click("#rec");
  await page.waitForFunction(() => !live && !busy);
  if (i === 5) await shot("4-recorded-ar");
  await page.click("#next");
}
const all = await save();
await shot("5-send-ar");
assert.match(all.name, /^eqraa_set3_[A-HJ-NP-Z2-9]{6}\.zip$/);
assert.equal(clips.length, 24);
assert.deepEqual(Object.keys(all.files), ["consent.json", ...clips.map(c => `${c.name}.wav`)]);
const plan = JSON.parse(fs.readFileSync(new URL("../fast_test/volunteer_ayat.json", import.meta.url)));
assert.deepEqual([...new Set(clips.map(c => c.id))].sort(), [...plan.shared, ...plan.sets[3]].sort());
assert.deepEqual(Object.keys(all.consent), ["code", "set", "date", "consent_text_version", "language", "age", "microphone", "microphone_settings", "sex"]);
assert.deepEqual([all.consent.set, all.consent.age, all.consent.sex, all.consent.microphone], ["3", "adult", "woman", "wired headset"]);
assert.match(all.consent.date, /^\d{4}-\d\d-\d\d$/);
assert.equal(all.consent.microphone_settings.length, 1);  // the same for every clip, and no device name
assert.deepEqual(Object.keys(all.consent.microphone_settings[0]), ["noiseSuppression", "echoCancellation", "autoGainControl", "sampleRate"]);
const wav = all.files[`${clips[0].name}.wav`];
assert.equal(wav.readUInt32LE(24), 16000);
assert.ok(wav.length > 32000);

// 2. Someone under 18, in English, who stops after two clips.
await open();
await page.click("#language");
await page.check("input[value=phone]", { force: true });
await page.check("input[value=adult]", { force: true });
await page.check("#agree");
await page.check("input[value='under 18']", { force: true });
assert.equal(await page.isChecked("#agree"), false);      // a tick made as an adult doesn't count
await page.check("#agree");
assert.equal(await ready(), false);                       // the parent or guardian hasn't agreed
await page.check("#guardian");
assert.equal(await ready(), true);
await shot("6-consent-under18-en");
await page.click("#go");
await record(); await page.click("#next"); await record();
await page.click("#early");
const some = await save();
await shot("7-send-en");
assert.equal(Object.keys(some.files).length, 3);
assert.deepEqual([some.consent.age, some.consent.guardian_agreed], ["under 18", true]);
assert.ok(some.consent.set in plan.sets);

// 3. Every ayah fits a small phone.
await page.setViewportSize({ width: 360, height: 640 });
await page.click("#more");
for (const id of await page.evaluate(() => Object.keys(PAGE.ayat))) {
  await page.evaluate(id => { clips[at] = { name: "x", id, speed: "normal" }; show(); }, id);
  const [wide, tall] = await page.evaluate(() => [document.documentElement.scrollWidth, $("rec").getBoundingClientRect().bottom]);
  assert.ok(wide <= 360, `${id} is too wide`);
  if (tall > 640) console.log(`note: ${id} pushes the record button to ${Math.round(tall)} of 640 pixels`);
}

// The page may not send anything, even on purpose.
assert.equal(await page.evaluate(() => fetch("https://example.com/").then(() => "SENT", () => "refused")), "refused");
assert.deepEqual(requests.filter(u => !/^(file|data|blob):/.test(u) && u !== "https://example.com/"), []);
assert.deepEqual(errors.filter(e => !e.includes("example.com")), []);
await browser.close();
console.log("ok: adult and under-18 recordings are complete, and nothing was sent over the network");
