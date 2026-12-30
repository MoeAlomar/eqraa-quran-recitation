// Use record_others.html the way volunteers would, on a phone-sized screen, with a fake microphone (a beeping sound).
//     node browser_check/test_recorder.js [folder for screenshots] [address]
// Without an address it opens the page as a file, and only saving can be tested. With the address of a running
// collect/server.py, such as http://localhost:8000/, it also sends a recording and deletes it again.
// It uses Edge. Set BROWSER_PATH to use another Chromium browser.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const shots = process.argv[2], server = process.argv[3];
const page_url = server ?? new URL("../fast_test/record_others.html", import.meta.url).href;
const browser = await chromium.launch({ headless: true,
  ...(process.env.BROWSER_PATH ? { executablePath: process.env.BROWSER_PATH } : { channel: "msedge" }),
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
const requests = [], errors = [];
let page;
async function open(hash = "") {
  const context = await browser.newContext({ ignoreHTTPSErrors: !!server?.includes("localhost"), viewport: { width: 390, height: 760 }, deviceScaleFactor: 2 });
  page = await context.newPage();
  page.on("request", r => requests.push(`${r.method()} ${r.url()}`));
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
// Read the zip from the page's memory: it is what gets saved or sent.
async function finished() {
  const [name, text] = await page.evaluate(async () => {
    const f = makeFile(), u = new Uint8Array(await f.arrayBuffer());
    let s = ""; for (const x of u) s += String.fromCharCode(x);
    return [f.name, btoa(s)];
  });
  const zip = Buffer.from(text, "base64"), files = {};       // not compressed, so each file is stored as it is
  for (let p = 0; zip.readUInt32LE(p) === 0x04034b50;) {
    const size = zip.readUInt32LE(p + 18), n = zip.readUInt16LE(p + 26), at = p + 30 + n;
    files[zip.toString("utf8", p + 30, at)] = zip.subarray(at, at + size);
    p = at + size;
  }
  if (server) {
    assert.equal(requests.filter(r => r.startsWith("POST")).length, sent, "nothing is sent before they press Send");
    await page.click("#share");
    await page.waitForFunction(() => sent && sent !== "sending");
    assert.equal(await page.evaluate(() => sent), "sent");
    sent += 1;
  } else {
    const [d] = await Promise.all([page.waitForEvent("download"), page.click("#share")]);
    assert.ok(fs.readFileSync(await d.path()).equals(zip));
  }
  return { name, files, consent: JSON.parse(files["consent.json"]) };
}
let sent = 0;

// 1. Someone records everything, in set 3.
await open("#3");
await shot("1-consent-ar");
assert.equal(await ready(), false);
await page.fill("#name", " ");
await page.check("input[value='wired headset']", { force: true });
assert.equal(await ready(), false);                       // nobody has agreed yet
await page.check("#agree");
assert.equal(await ready(), false);                       // a name or nickname is needed too
await page.fill("#name", "Test name");
assert.equal(await ready(), false);                       // and the riwayah
await page.check("input[value=warsh]", { force: true });
assert.equal(await ready(), false);                       // the text is Hafs, so Warsh readers are thanked and can't start
assert.equal(await page.textContent("#warsh"), await page.evaluate(() => t("warsh")));
await shot("1b-warsh-ar");
await page.check("input[value=hafs]", { force: true });
assert.equal(await page.textContent("#warsh"), "");
assert.equal(await ready(), true);
await page.check("input[value='a little']", { force: true });
await page.check("input[value=woman]", { force: true });
await page.check("input[value='18-39']", { force: true });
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
const all = await finished();
await shot("5-send-ar");
assert.match(all.name, /^eqraa_set3_[A-HJ-NP-Z2-9]{8}\.zip$/);
assert.equal(clips.length, 8);
assert.deepEqual(Object.keys(all.files), ["consent.json", ...clips.map(c => `${c.name}.wav`)]);
const plan = JSON.parse(fs.readFileSync(new URL("../fast_test/volunteer_ayat.json", import.meta.url)));
assert.deepEqual([...new Set(clips.map(c => c.id))].sort(), [...plan.shared, ...plan.sets[3]].sort());
assert.deepEqual(Object.keys(all.consent), ["code", "person", "name", "set", "date", "consent_text_version", "language", "agreed", "microphone", "microphone_settings", "sex", "age", "tajweed", "riwayah"]);
assert.deepEqual([all.consent.tajweed, all.consent.riwayah], ["a little", "hafs"]);
assert.deepEqual([all.consent.set, all.consent.agreed, all.consent.sex, all.consent.microphone], ["3", true, "woman", "wired headset"]);
assert.match(all.consent.date, /^\d{4}-\d\d-\d\d$/);
assert.equal(all.consent.microphone_settings.length, 1);  // the same for every clip, and no device name
assert.deepEqual(Object.keys(all.consent.microphone_settings[0]), ["noiseSuppression", "echoCancellation", "autoGainControl", "sampleRate"]);
const wav = all.files[`${clips[0].name}.wav`];
assert.equal(wav.readUInt32LE(24), 16000);
assert.ok(wav.length > 32000);

if (server) {                                             // the same person gets other ayat, but stays a training voice
  await shot("5b-sent-ar");
  await page.click("#another");
  const next = await page.evaluate(() => consent);
  assert.equal(next.person, all.consent.person);
  assert.notEqual(next.code, all.consent.code);
  assert.ok("12456".includes(next.set), next.set);
  assert.equal(await page.evaluate(() => takes.size + at), 0);
  await page.reload();
  assert.equal(await page.inputValue("#name"), "Test name");
}

// 2. Someone in English stops after two clips.
await open();
await page.click("#language");
assert.equal(await page.isVisible("#other"), false);
await page.fill("#name", "Someone");
await page.check("#agree");
await page.check("input[value=hafs]", { force: true });
assert.equal(await ready(), false);                       // the microphone question needs an answer too
await page.check("input[name=microphone][value=other]", { force: true });
assert.equal(await ready(), true);                        // writing which one is optional
await page.fill("#other", "Car microphone");
await page.uncheck("#agree");
assert.equal(await ready(), false);                       // taking the tick away stops it again
await page.check("#agree");
await shot("6-consent-en");
await page.click("#go");
await record(); await page.click("#next"); await record();
await page.click("#early");
const some = await finished();
await shot("7-send-en");
assert.equal(Object.keys(some.files).length, 3);
assert.ok(some.consent.set in plan.sets);
assert.deepEqual([some.consent.microphone, some.consent.microphone_other], ["other", "Car microphone"]);

// 3. Every ayah fits a small phone.
await page.setViewportSize({ width: 360, height: 640 });
await page.click("#more");
for (const id of await page.evaluate(() => Object.keys(PAGE.ayat))) {
  await page.evaluate(id => { clips[at] = { name: "x", id, speed: "normal" }; show(); }, id);
  const [wide, tall] = await page.evaluate(() => [document.documentElement.scrollWidth, $("rec").getBoundingClientRect().bottom]);
  assert.ok(wide <= 360, `${id} is too wide`);
  if (tall > 640) console.log(`note: ${id} pushes the record button to ${Math.round(tall)} of 640 pixels`);
}

// 4. Deleting with the code.
await open();
assert.equal(await page.isVisible("#remove"), !!server);
if (server) {
  await page.click("#removeOpen");
  for (const [code, answer] of [["AAAAAAAA", "delete_unknown"], [some.consent.code.toLowerCase(), "deleted"]]) {
    await page.fill("#removeCode", code);
    await page.click("#removeGo");
    await page.waitForFunction(a => $("removed").textContent === t(a), answer);
  }
  await shot("8-delete-ar");
}

// The page may talk only to its own server, even on purpose.
assert.equal(await page.evaluate(() => fetch("https://example.com/").then(() => "SENT", () => "refused")), "refused");
const outside = requests.filter(u => !/ (file|data|blob):/.test(u) && !u.includes("//example.com/") && !(server && u.includes(` ${server}`)));
assert.deepEqual(outside, []);
assert.deepEqual(errors.filter(e => !e.includes("example.com") && !(server && e.includes("404"))), []);
await browser.close();
console.log(`ok: both recordings are complete, and ${server ? "they reached only our own server" : "nothing was sent over the network"}`);
