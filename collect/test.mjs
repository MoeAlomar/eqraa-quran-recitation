import { test } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { Hasher as Theirs } from "gearhash-jit";
import { Hasher as Ours } from "./gearhash.mjs";
import { receive } from "./receive.mjs";
import { memory } from "./local.mjs";
import text from "../fast_test/volunteer_text.json" with { type: "json" };
import plan from "../fast_test/volunteer_ayat.json" with { type: "json" };

const [A, B] = plan.train.map(a => a.map(n => String(n).padStart(3, "0")).join(""));
const consent = { code: "ABCDEFGH", device: "DDDDDDDD", name: "x", group: "train", agreed: true, riwayah: "hafs", age: 30, sex: "man", microphone: "phone", tajweed: "yes", consent_text_version: text.version };
function wav(seconds = 1, rate = 16000) {
  const n = Math.floor(seconds * 16000) * 2, b = Buffer.alloc(44 + n, 1);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(n, 40);
  return b;
}
function zip(change = {}, clips = { [`${A}_normal.wav`]: wav() }, how = 0) {
  const parts = [];
  for (const [name, data] of [["consent.json", Buffer.from(JSON.stringify({ ...consent, ...change }))], ...Object.entries(clips)]) {
    const h = Buffer.alloc(30);
    h.writeUInt32LE(0x04034b50, 0); h.writeUInt16LE(how, 8); h.writeUInt32LE(data.length, 18); h.writeUInt32LE(data.length, 22); h.writeUInt16LE(Buffer.byteLength(name), 26);
    parts.push(h, Buffer.from(name), data);
  }
  const end = Buffer.alloc(68); end.writeUInt32LE(0x02014b50, 0); end.writeUInt32LE(0x06054b50, 46);
  return Buffer.concat([...parts, end]);
}
const call = (store, method, path, body) => receive(new Request(`https://eqraa.website${path}`, { method, body }), store);
const send = async (store, body, part = "1-of-1") => (await call(store, "POST", `/upload?part=${part}`, body)).status;
const count = async store => (await call(store, "GET", "/counts")).json();

test("a good recording is kept exactly, in as many parts as the page sends", async () => {
  const s = memory(), one = zip({ age: 25, tajweed: "a little" }), two = zip({}, { [`${B}_normal.wav`]: wav() });
  assert.equal(await send(s, one, "1-of-2"), 201);
  assert.equal(await send(s, two, "2-of-2"), 201);
  assert.deepEqual(Buffer.from(s.files.get("recordings/ABCDEFGH/1-of-2.zip")), one);
  assert.deepEqual(Buffer.from(s.files.get("recordings/ABCDEFGH/2-of-2.zip")), two);
  assert.deepEqual(await count(s), { [A]: 1, [B]: 1 });
});
test("bad uploads are refused and leave nothing", async () => {
  const clip = `${A}_normal.wav`, bad = {
    "not a zip": Buffer.from("hello"), empty: Buffer.alloc(0), "no clips": zip({}, {}), "cut off": zip().subarray(0, 5000), "no list at the end": zip().subarray(0, -68), "the last byte is missing": zip().subarray(0, -1),
    compressed: zip({}, undefined, 8), path: zip({}, { "../../evil.wav": wav() }), "an ayah we didn't ask for": zip({}, { "001001_normal.wav": wav() }),
    "a test ayah in a training voice": zip({}, { [`${plan.test[0]}_normal.wav`]: wav() }), "not a WAV": zip({}, { [clip]: Buffer.alloc(9000) }),
    "wrong rate": zip({}, { [clip]: wav(1, 48000) }), "too short": zip({}, { [clip]: wav(0.1) }), "too long": zip({}, { [clip]: wav(61) }),
    "no tick": zip({ agreed: false }), "old policy": zip({ consent_text_version: "1" }), "extra field": zip({ email: "x" }), "no name": zip({ name: " " }),
    "bad code": zip({ code: "../x" }), warsh: zip({ riwayah: "warsh" }), "no sex": zip({ sex: undefined }), "no tajweed answer": zip({ tajweed: undefined }), "unknown microphone": zip({ microphone: "x" }), "other, but which one": zip({ microphone: "other" }), "no age": zip({ age: undefined }), "too young": zip({ age: 17 }), "age as text": zip({ age: "25" }), "odd group": zip({ group: "toString" }),
  };
  const s = memory();
  for (const [why, body] of Object.entries(bad)) assert.equal(await send(s, body), 422, why);
  for (const part of ["0-of-1", "2-of-1", "1-of-13", "x"]) assert.equal(await send(s, zip(), part), 422, part);
  assert.equal(await send(s, Buffer.alloc(4_400_000)), 413);
  assert.equal(s.files.size, 0);
});
test("one set from each device, but a phone may repeat its own", async () => {
  const s = memory();
  assert.equal(await send(s, zip()), 201);
  assert.equal(await send(s, zip()), 201);
  assert.deepEqual(await count(s), { [A]: 1 });
  assert.equal(await send(s, zip({ code: "BBBBBBBB" })), 409);
  assert.equal(await send(s, zip({ code: "BBBBBBBB", device: "EEEEEEEE" })), 201);
  assert.deepEqual(await count(s), { [A]: 2 });
});
test("a test voice is not counted", async () => {
  const s = memory();
  assert.equal(await send(s, zip({ group: "test" }, { [`${plan.test[0]}_normal.wav`]: wav() })), 201);
  assert.deepEqual(await count(s), {});
});
test("deleting removes every part, and the device may send again", async () => {
  const s = memory();
  await send(s, zip(), "1-of-2"); await send(s, zip({}, { [`${B}_normal.wav`]: wav() }), "2-of-2");
  assert.equal((await call(s, "DELETE", "/recordings/BBBBBBBB")).status, 404);
  assert.equal((await call(s, "DELETE", "/recordings/ABCDEFGH")).status, 204);
  assert.deepEqual([...s.files.keys()], ["index/ABCDEFGH.deleted"]);
  assert.equal((await call(s, "DELETE", "/recordings/ABCDEFGH")).status, 404);
  assert.equal(await send(s, zip()), 410);
  assert.equal(await send(s, zip({ code: "BBBBBBBB" })), 201);
});
test("nothing can be listed or downloaded, and a broken storage gives an error the page understands", async () => {
  const s = memory();
  await send(s, zip());
  for (const path of ["/recordings/ABCDEFGH", "/recordings", "/index", "/upload"]) assert.equal((await call(s, "GET", path)).status, 404);
  const log = console.error; console.error = () => {};
  assert.equal(await send({ list: async () => { throw new Error("down"); } }, zip()), 502);
  console.error = log;
});
test("a message becomes one email, and only a picture may come with it", async () => {
  const post = async (change = {}, picture) => {
    const form = new FormData(), mails = [];
    for (const [k, v] of Object.entries({ kind: "question", title: "عنوان", message: "تفاصيل", email: "", ayah: "", website: "", ...change })) form.set(k, v);
    if (picture) form.set("picture", picture);
    const answer = await receive(new Request("https://eqraa.website/message", { method: "POST", body: form }), memory(), async mail => mails.push(mail));
    return [answer.status, mails];
  };
  const [status, [mail]] = await post({ email: "someone@example.com", ayah: "55:46", title: "a\nBcc: b" }, new File(["abc"], "../x.html", { type: "image/png" }));
  assert.equal(status, 201);
  assert.deepEqual([mail.subject, mail.replyTo, mail.text], ["استفسار: a Bcc: b", "someone@example.com", "تفاصيل\n\nالآية: 55:46\nالبريد: someone@example.com"]);
  assert.deepEqual([mail.attachments[0].filename, mail.attachments[0].content.byteLength], ["screenshot.png", 3]);
  const [, [plain]] = await post();
  assert.deepEqual([plain.text, "replyTo" in plain, "attachments" in plain], ["تفاصيل\n", false, false]);
  for (const bad of [{ kind: "toString" }, { title: " " }, { message: "" }, { email: "a@b" }, { email: "a@b.co, c@d.co" }]) assert.deepEqual(await post(bad), [422, []]);
  assert.deepEqual(await post({}, new File(["<script>"], "x.png", { type: "image/svg+xml" })), [422, []]);
  assert.deepEqual(await post({ website: "x" }), [201, []]);                 // a spam program thinks it worked
  const failing = await receive(new Request("https://eqraa.website/message", { method: "POST", body: (() => { const f = new FormData(); f.set("kind", "question"); f.set("title", "a"); f.set("message", "b"); return f; })() }), memory(), async () => { throw new Error("no email"); });
  assert.equal(failing.status, 502);                                         // the page then says it wasn't sent
});
test("our gear hash cuts exactly where the package does", () => {
  for (const mask of [0xffffn << 48n, 0xff0000000000n, 0x3ffn]) {
    const ours = new Ours(mask), theirs = new Theirs(mask), bytes = randomBytes(1_000_000);
    for (let at = 0, n; at < bytes.length; at += n) {
      const piece = bytes.subarray(at, at + 50_000), cut = theirs.nextMatch(piece);
      assert.equal(ours.nextMatch(piece), cut);
      if (cut > 0 && at % 2) { ours.resetHash(); theirs.resetHash(); }
      n = cut > 0 ? cut : piece.length;
    }
  }
});
