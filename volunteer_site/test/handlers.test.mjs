import {test} from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {makeHandlers, Refused} from "../lib/handlers.mjs";
import plan from "../lib/plan.mjs";

const {flac} = createRequire(import.meta.url)("../lib/flac.cjs");
const clip = name => ({name, bytes: flac(Float32Array.from({length: 16000}, (_, i) => Math.sin(i / 5) * 0.4))});
const [A, B, C] = plan.train;

function site() {
  const data = new Map(), commits = [], removed = [];
  const store = {get: async k => data.has(k) ? structuredClone(data.get(k)) : null, set: async (k, v) => { data.set(k, structuredClone(v)); }, delete: async k => { data.delete(k); }};
  const hub = {upload: async (files, title) => { commits.push({files: files.map(f => f.path), title}); }, remove: async code => { removed.push(code); }};
  return {data, commits, removed, h: makeHandlers({store, hub, plan, perHour: 5})};
}
const consent = (over = {}) => JSON.stringify({code: "ABCDEFGH", device: "DEVQCE22", name: "Moe", group: "train", date: "2026-12-31",
  consent_text_version: plan.version, language: "ar", agreed: true, microphone: "phone", microphone_settings: [], riwayah: "hafs", ...over});
const refused = (status) => e => e instanceof Refused && e.status === status;

test("a set in two parts is one person, one commit each, counted once", async () => {
  const s = site();
  await s.h.upload({consent: consent(), clips: [clip(`${A}_normal.flac`), clip(`${A}_fast.flac`)]});
  await s.h.upload({consent: consent(), clips: [clip(`${B}_normal.flac`)]});
  await s.h.upload({consent: consent(), clips: [clip(`${B}_normal.flac`)]});   // sent again: no double count
  assert.equal(s.commits.length, 3);
  assert.deepEqual(s.commits[0].files, ["recordings/ABCDEFGH/consent.json", `recordings/ABCDEFGH/${A}_normal.flac`, `recordings/ABCDEFGH/${A}_fast.flac`]);
  assert.deepEqual(await s.h.counts(), {[A]: 1, [B]: 1});
});

test("one set from each device", async () => {
  const s = site();
  await s.h.upload({consent: consent(), clips: [clip(`${A}_normal.flac`)]});
  await assert.rejects(s.h.upload({consent: consent({code: "HGFEDCBA"}), clips: [clip(`${A}_normal.flac`)]}), refused(409));
  await assert.rejects(s.h.upload({consent: consent({device: "PTHER222"}), clips: [clip(`${A}_normal.flac`)]}), refused(409));
});

test("only the page's own uploads", async () => {
  const s = site();
  await assert.rejects(s.h.upload({consent: "{", clips: [clip(`${A}_normal.flac`)]}), refused(422));
  await assert.rejects(s.h.upload({consent: consent({agreed: false}), clips: [clip(`${A}_normal.flac`)]}), refused(422));
  await assert.rejects(s.h.upload({consent: consent({consent_text_version: "1"}), clips: [clip(`${A}_normal.flac`)]}), refused(422));
  await assert.rejects(s.h.upload({consent: consent({extra: 1}), clips: [clip(`${A}_normal.flac`)]}), refused(422));
  await assert.rejects(s.h.upload({consent: consent(), clips: [clip(`${A}_normal.wav`)]}), refused(422));
  await assert.rejects(s.h.upload({consent: consent(), clips: [clip(`f01_normal.flac`)]}), refused(422));   // a test ayah, for a training voice
  await assert.rejects(s.h.upload({consent: consent(), clips: []}), refused(422));
  assert.equal(s.commits.length, 0);
  await s.h.upload({consent: consent({group: "test"}), clips: [clip(`f01_normal.flac`)]});
  assert.deepEqual(await s.h.counts(), {});                          // test voices are not counted
});

test("no more than 30 ayat-clips from one person, across parts", async () => {
  const s = site(), names = plan.train.slice(0, 31).map(a => `${a}_normal.flac`);
  await s.h.upload({consent: consent(), clips: names.slice(0, 20).map(clip)});
  await assert.rejects(s.h.upload({consent: consent(), clips: names.slice(20).map(clip)}), refused(422));
});

test("deleting by code removes the files, the device and the counts", async () => {
  const s = site();
  await s.h.upload({consent: consent(), clips: [clip(`${A}_normal.flac`), clip(`${C}_fast.flac`)]});
  await assert.rejects(s.h.remove("NOPE"), refused(404));
  await s.h.remove("ABCDEFGH");
  assert.deepEqual(s.removed, ["ABCDEFGH"]);
  assert.deepEqual(await s.h.counts(), {[A]: 0, [C]: 0});
  await assert.rejects(s.h.upload({consent: consent(), clips: [clip(`${A}_normal.flac`)]}), refused(410));
  await s.h.upload({consent: consent({code: "JKLMNPQR"}), clips: [clip(`${A}_normal.flac`)]});   // the device may send again
});

test("a site-wide hourly limit, with no addresses saved", async () => {
  const s = site();
  for (let i = 0; i < 5; i++) await s.h.upload({consent: consent(), clips: [clip(`${plan.train[i]}_normal.flac`)]});
  await assert.rejects(s.h.upload({consent: consent(), clips: [clip(`${plan.train[9]}_normal.flac`)]}), refused(429));
  assert.ok([...s.data.keys()].every(k => !/\d+\.\d+\.\d+\.\d+/.test(k)));
});
