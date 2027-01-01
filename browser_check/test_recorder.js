// Use record_others.html the way volunteers would, on a phone-sized screen, with a fake microphone (a beeping sound).
//     node browser_check/test_recorder.js [folder for screenshots] [address]
// Without an address it opens the page as a file, and only saving can be tested. With the address of a running
// collect/local.mjs, such as http://localhost:8000/, it also sends a recording and deletes it again.
// It uses Edge. Set BROWSER_PATH to use another Chromium browser.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";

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
    assert.equal(zip.readUInt32LE(p + 14), zlib.crc32(zip.subarray(at, at + size)), "the zip holds the right checksums");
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

// Write to us with the form under every screen. Online, Netlify's forms service takes the message.
async function write(ayah, picture) {
  const say = () => page.textContent("#contactSay"), words = key => page.evaluate(key => t(key), key), send = () => page.click("#contactSend");
  await page.evaluate(() => { const real = fetch; window.fetch = (...a) => { window.fetch = real; window.posted = Object.fromEntries([...a[1].body].map(([k, v]) => [k, v.name ?? v])); return real(...a); }; });
  await send();
  assert.equal(await say(), await words("contact_missing"));
  await page.click("#contact .choices label:nth-child(2)");
  await page.fill("#contactSubject", "عنوان");
  await page.fill("#contactMessage", "تفاصيل");
  await page.fill("#contactEmail", "someone@");
  await send();
  assert.equal(await say(), await words("contact_bad_email"));
  await page.fill("#contactEmail", "");                                       // it may stay empty
  if (picture) {
    await page.setInputFiles("#contactPicture", { name: "big.png", mimeType: "image/png", buffer: Buffer.alloc(7_000_001) });
    await send();
    assert.equal(await say(), await words("contact_big"));
    await page.setInputFiles("#contactPicture", { name: "screen.png", mimeType: "image/png", buffer: Buffer.alloc(1000, 1) });
  }
  await send();
  await page.waitForFunction(() => $("contactSay").textContent === t("contact_sent"));
  assert.deepEqual(await page.evaluate(() => posted), { "form-name": "contact", ayah, website: "", kind: "suggestion", title: "عنوان", message: "تفاصيل", email: "", ...(picture && { picture: "screen.png" }) });
  assert.equal(await page.inputValue("#contactMessage"), "");
  const sent = requests.filter(r => r.startsWith("POST"));
  assert.equal(sent.at(-1), `POST ${server}`);
  requests.splice(requests.lastIndexOf(sent.at(-1)), 1);                      // the counts below are of recordings only
}

// 1. Someone records everything, as a training voice.
await open("#train");
await shot("1-consent-ar");
assert.equal(await page.isVisible("#contact"), !!server);
if (server) await write("");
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
assert.equal(await ready(), false);                       // all the other questions too
await page.check("input[value='a little']", { force: true });
await page.check("input[value=woman]", { force: true });
await page.locator("#age").pressSequentially("1");
assert.equal(await page.textContent("#young"), "");       // they may still be typing
await page.locator("#age").pressSequentially("٧");         // Arabic digits work too, and 17 can't start
assert.deepEqual([await page.inputValue("#age"), await ready()], ["17", false]);
assert.equal(await page.textContent("#young"), await page.evaluate(() => t("young")));
await shot("1d-young-ar");
await page.fill("#age", "25 years");
assert.deepEqual([await page.inputValue("#age"), await page.textContent("#young"), await ready()], ["25", "", true]);
await shot("1e-age-ar");
await page.click("#go");
assert.equal(await page.isVisible("#rec"), false);        // the tips come first
await shot("1c-tips-ar");
await page.click("#begin");
await shot("2-recite-ar");
for (let i = 0; i < 10; i++) {                             // the counter goes to 8, and they go on for 2 more
  const c = await page.evaluate(() => clips[at]);
  assert.equal(c.name, `${c.id}_normal`);
  assert.equal(await page.textContent("#text"), await page.evaluate(id => PAGE.ayat[id], c.id));
  assert.equal(await page.textContent("#place"), await page.evaluate(([k, n]) => t(k, { n }), [i < 8 ? "place" : "place_more", i + 1]));
  if (i === 1 && server) {                                 // the recordings are still there after writing to us
    await write(`${+c.id.slice(0, 3)}:${+c.id.slice(3)}`, true);
    assert.deepEqual(await page.evaluate(() => [takes.size, at]), [1, 1]);
  }
  await page.click("#rec");
  await recording();
  await page.waitForTimeout(1100);
  if (i === 5) await shot("3-recording-ar");
  await page.click("#rec");
  await page.waitForFunction(() => !live && !busy);
  if (i === 5) await shot("4-recorded-ar");
  assert.equal(await page.isVisible("#enough"), i === 7);
  if (i === 7) await shot("4b-eight-ar");
  await page.click(i < 9 ? "#next" : "#early");
}
const clips = await page.evaluate(() => clips);
const all = await finished();
await shot("5-send-ar");
assert.match(all.name, /^eqraa_[A-HJ-NP-Z2-9]{8}\.zip$/);
assert.equal(clips.length, 10);
assert.deepEqual(Object.keys(all.files), ["consent.json", ...clips.map(c => `${c.name}.wav`)]);
const plan = JSON.parse(fs.readFileSync(new URL("../fast_test/volunteer_ayat.json", import.meta.url)));
const train = new Set(plan.train.map(k => k.map(n => String(n).padStart(3, "0")).join("")));
assert.equal(new Set(clips.map(c => c.id)).size, 10);     // no ayah twice
assert.ok(clips.every(c => train.has(c.id)));             // and no test ayah
assert.deepEqual(Object.keys(all.consent), ["code", "device", "name", "group", "date", "consent_text_version", "language", "agreed", "age", "microphone", "microphone_settings", "sex", "tajweed", "riwayah"]);
assert.deepEqual([all.consent.age, all.consent.tajweed, all.consent.riwayah], [25, "a little", "hafs"]);
assert.deepEqual([all.consent.group, all.consent.agreed, all.consent.sex, all.consent.microphone], ["train", true, "woman", "wired headset"]);
assert.match(all.consent.date, /^\d{4}-\d\d-\d\d$/);
assert.equal(all.consent.microphone_settings.length, 1);  // the same for every clip, and no device name
assert.deepEqual(Object.keys(all.consent.microphone_settings[0]), ["noiseSuppression", "echoCancellation", "autoGainControl", "sampleRate"]);
const wav = all.files[`${clips[0].name}.wav`];
assert.equal(wav.readUInt32LE(24), 16000);
assert.ok(wav.length > 32000);

// A long recording goes in small zips that together hold every clip once.
const split = await page.evaluate(async () => {
  const before = [clips, new Map(takes)];
  clips = Array.from({ length: 7 }, (_, i) => ({ name: `clip${i}` })); takes.clear();
  clips.forEach((c, i) => takes.set(c.name, new Uint8Array(1_200_000 + i)));
  const all = pieces(), names = await Promise.all(all.map(async z => new TextDecoder("latin1").decode(await z.arrayBuffer()).match(/PK\x03\x04[^]{26}(consent\.json|clip\d\.wav)/g).map(m => m.slice(30))));
  clips = before[0]; takes.clear(); before[1].forEach((v, k) => takes.set(k, v));
  return { sizes: all.map(z => z.size), names };
});
assert.deepEqual(split.names, [["consent.json", "clip0.wav", "clip1.wav", "clip2.wav"], ["consent.json", "clip3.wav", "clip4.wav", "clip5.wav"], ["consent.json", "clip6.wav"]]);
assert.ok(split.sizes.every(n => n < 4_300_000));

if (server) {                                             // one set from each device
  await shot("5b-sent-ar");
  await write("");
  const working = server;
  await page.route(working, route => route.abort());        // no connection: what they wrote stays
  await page.click("#contact .choices label"); await page.fill("#contactSubject", "a"); await page.fill("#contactMessage", "b"); await page.click("#contactSend");
  await page.waitForFunction(() => $("contactSay").textContent === t("contact_failed"));
  assert.equal(await page.inputValue("#contactMessage"), "b");
  await page.unroute(working);
  requests.splice(requests.findLastIndex(r => r.startsWith("POST")), 1);
  errors.splice(errors.findIndex(e => e.includes("ERR_FAILED")), 1);
  assert.equal(await page.isVisible("#more"), false);
  await page.reload();
  assert.deepEqual([await page.isVisible("#already"), await page.isVisible("#consent")], [true, false]);
  await shot("5c-already-ar");
}

// How the page draws. 200 people: about 1 in 5 is a test voice, and the ayat with the fewest recordings come first.
const drawn = await page.evaluate(() => {
  const all = Object.keys(PAGE.ayat).filter(id => !PAGE.test.includes(id)), before = [consent, clips, counts];
  const person = group => { consent = { group }; clips = []; while (!full()) addClip(); return clips.map(c => c.id); };
  counts = Object.fromEntries(all.slice(60).map(id => [id, 1]));
  const least = person("train").filter(id => boost(id) === 1), rare = new Set(all.slice(0, 60));
  counts = {};
  location.hash = "";
  const test = person("test"), many = Array.from({ length: 140 }, () => person("train")).flat(),
    part = (ids, w) => ids.filter(id => boost(id) === w).length / ids.length, kinds = [2, 1.5, 1].map(w => ({ w, list: part(all, w), drawn: part(many, w) })),
    groups = Array.from({ length: 200 }, () => newGroup());
  [consent, clips, counts] = before;
  return { kinds, least: least.every(id => rare.has(id)), n: [new Set(least).size, new Set(test).size],
    test: test.slice(0, 16).sort().join() === [...PAGE.test].sort().join(), tests: groups.filter(g => g === "test").length };
});
assert.deepEqual([drawn.least, drawn.test, drawn.n[1]], [true, true, 30]);
const sum = drawn.kinds.reduce((n, k) => n + k.w * k.list, 0);
for (const k of drawn.kinds) {                             // ظ 2 times, ض and غ 1.5 times, the rest once
  assert.ok(Math.abs(k.drawn - k.w * k.list / sum) < 0.03, JSON.stringify(k));
  console.log(`${k.w} times: ${(100 * k.list).toFixed(1)}% of the list, ${(100 * k.drawn).toFixed(1)}% of 4,200 drawn`);
}
assert.ok(drawn.tests > 15 && drawn.tests < 75, `${drawn.tests} of 200 are test voices`);

// 2. Someone in English stops after two clips.
await open("#test");
await page.click("#language");
assert.equal(await page.isVisible("#other"), false);
await page.fill("#name", "Someone");
await page.fill("#age", "40");
await page.check("#agree");
await page.check("input[value=hafs]", { force: true });
assert.equal(await ready(), false);                       // the microphone question needs an answer too
await page.check("input[name=microphone][value=other]", { force: true });
await page.check("input[value=no]", { force: true });
assert.equal(await ready(), false);                       // whose voice?
await page.check("input[value=man]", { force: true });
assert.equal(await ready(), false);                       // which other microphone?
await page.fill("#other", "Car microphone");
assert.equal(await ready(), true);
await page.uncheck("#agree");
assert.equal(await ready(), false);                       // taking the tick away stops it again
await page.check("#agree");
await shot("6-consent-en");
await page.click("#go");
await page.click("#begin");
await record(); await page.click("#next"); await record();
await page.click("#early");
const some = await finished();
await shot("7-send-en");
assert.equal(Object.keys(some.files).length, 3);
assert.equal(some.consent.group, "test");
assert.ok(Object.keys(some.files).slice(1).every(f => plan.test.includes(f.split("_")[0])));
assert.deepEqual([some.consent.microphone, some.consent.microphone_other], ["other", "Car microphone"]);

// 3. Every ayah fits a small phone. (Checking all of them takes a while.)
await page.setViewportSize({ width: 360, height: 640 });
const low = [];
if (server) {
  await page.evaluate(() => { consent = { group: "test" }; clips = []; at = 0; addClip(); go("recite"); show(); });
} else await page.click("#more");
for (const id of await page.evaluate(() => Object.keys(PAGE.ayat))) {
  await page.evaluate(id => { clips[at] = { name: "x", id }; show(); }, id);
  const [wide, tall] = await page.evaluate(() => [document.documentElement.scrollWidth, $("rec").getBoundingClientRect().bottom]);
  assert.ok(wide <= 360, `${id} is too wide`);
  if (tall > 640) low.push([Math.round(tall), id]);
}
if (low.length) console.log(`note: ${low.length} ayat push the record button below 640 pixels, at most to ${low.sort((a, b) => b[0] - a[0])[0]}`);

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
  await page.evaluate(() => { remember({ sent: "AAAAAAAA" }); once(); });
  assert.equal(await page.isVisible("#consent"), false);
  await page.fill("#removeCode", all.consent.code);
  await page.evaluate(code => remember({ sent: code }), all.consent.code);
  await page.click("#removeGo");
  await page.waitForFunction(() => !$("consent").hidden);   // whoever deletes may take part again
}

// The page may talk only to its own server, even on purpose.
assert.equal(await page.evaluate(() => fetch("https://example.com/").then(() => "SENT", () => "refused")), "refused");
const outside = requests.filter(u => !/ (file|data|blob):/.test(u) && !u.includes("//example.com/") && !(server && u.includes(` ${server}`)));
assert.deepEqual(outside, []);
assert.deepEqual(errors.filter(e => !e.includes("example.com") && !(server && e.includes("404"))), []);
await browser.close();
console.log(`ok: both recordings are complete, and ${server ? "they reached only our own server" : "nothing was sent over the network"}`);
