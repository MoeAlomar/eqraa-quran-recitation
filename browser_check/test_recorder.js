// Use record_others.html once, the way a volunteer would, with a fake microphone (a beeping sound).
//     node browser_check/test_recorder.js
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const page_url = new URL("../fast_test/record_others.html", import.meta.url).href;
const browser = await chromium.launch({ channel: "msedge", headless: true,
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
const page = await browser.newPage(), requests = [], errors = [];
page.on("request", r => requests.push(r.url()));
page.on("pageerror", e => errors.push(e.message));
await page.goto(page_url);

// Nothing can be recorded before both boxes are ticked.
assert.equal(await page.isVisible("#rec"), false);
assert.equal(await page.isDisabled("#go"), true);
await page.check("#agree");
assert.equal(await page.isDisabled("#go"), true);
await page.check("#adult");
assert.equal(await page.isDisabled("#go"), true);          // the microphone question needs an answer too
await page.check("input[value='wired headset']");
assert.equal(await page.isDisabled("#go"), false);
await page.check("input[value=woman]");
await page.screenshot({ path: process.argv[2] ?? fileURLToPath(new URL("node_modules/consent.png", import.meta.url)), fullPage: true });
await page.click("#go");
assert.equal(await page.isVisible("#consent"), false);
const code = (await page.textContent("#speaker")).split(": ")[1];
assert.match(code, /^[A-HJ-NP-Z2-9]{6}$/);

const clips = await page.evaluate(() => CLIPS.map(c => c.name));
for (const i of clips.keys()) {
  await page.click("#rec");
  await page.waitForFunction(() => live && !busy);
  await page.waitForTimeout(1200);
  await page.click("#rec");
  await page.waitForFunction(n => !busy && takes.size === n, i + 1);
  if (i < clips.length - 1) await page.click("#next");
}
const [download] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
assert.equal(download.suggestedFilename(), `fast_test_recordings_${code}.zip`);

// Read the zip. It is not compressed, so each file is stored as it is.
const zip = fs.readFileSync(await download.path()), files = {};
for (let p = 0; zip.readUInt32LE(p) === 0x04034b50;) {
  const size = zip.readUInt32LE(p + 18), n = zip.readUInt16LE(p + 26), at = p + 30 + n;
  files[zip.toString("utf8", p + 30, at)] = zip.subarray(at, at + size);
  p = at + size;
}
assert.deepEqual(Object.keys(files), ["consent.json", ...clips.map(c => `${c}.wav`)]);
const consent = JSON.parse(files["consent.json"]);
assert.deepEqual(Object.keys(consent), ["code", "date", "consent_text_version", "adult", "microphone", "microphone_settings", "sex"]);
assert.equal(consent.code, code);
assert.equal(consent.sex, "woman");
assert.equal(consent.microphone, "wired headset");
assert.equal(consent.microphone_settings.length, 1);       // the same for every clip, and no device name
assert.deepEqual(Object.keys(consent.microphone_settings[0]), ["noiseSuppression", "echoCancellation", "autoGainControl", "sampleRate"]);
console.log(JSON.stringify(consent));
assert.match(consent.date, /^\d{4}-\d\d-\d\d$/);
const wav = files[`${clips[0]}.wav`];
assert.equal(wav.readUInt32LE(24), 16000);
assert.ok(wav.length > 32000);

assert.deepEqual(errors, []);
assert.deepEqual(requests.filter(u => !/^(file|data|blob):/.test(u)), []);
await browser.close();
console.log(`ok: ${clips.length} clips, ${Object.keys(files).length} files in the zip, nothing sent over the network`);
