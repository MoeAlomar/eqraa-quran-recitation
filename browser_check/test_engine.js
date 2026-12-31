// node --test browser_check/test_engine.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { dropEos, readWav, resampler, still, symbolsInOrder, transcript, when } from "./engine.js";

test("the extra [EOS] symbol is counted as blank", () => {
  const p = dropEos([1, 2, 3, 4].map(Math.log)).map(Math.exp);
  [.3, .3, .4].forEach((x, i) => assert.ok(Math.abs(p[i] - x) < 1e-12));
});
test("transcript merges repeats, and a blank between two keeps both", () => {
  const rows = [0, 1, 1, 0, 1, 2, 2, 0].map(k => [0, 1, 2].map(i => +(i === k)));
  assert.equal(transcript(rows, ["", "a", "b"]), "aab");
  assert.deepEqual(when(rows, ["", "a", "b"]), [[1, 2], [4, 4], [5, 6]]);
});
test("symbols leave out [EOS]", () => {
  assert.deepEqual(symbolsInOrder({ phonemes: { "[EOS]": 1, b: 3, "[PAD]": 0, a: 2 } }), ["", "a", "b"]);
  assert.throws(() => symbolsInOrder({ phonemes: { "[PAD]": 0, a: 1 } }));
});
test("a WAV file with the wrong speed is refused", () => {
  const wav = rate => {
    const b = Buffer.alloc(48);
    b.write("RIFF", 0); b.write("WAVEfmt ", 8); b.write("data", 36);
    [[16, 16], [24, rate], [40, 4]].forEach(([at, v]) => b.writeUInt32LE(v, at));
    [[20, 1], [22, 1], [34, 16], [44, 16384]].forEach(([at, v]) => b.writeUInt16LE(v, at));
    return b.buffer.slice(b.byteOffset, b.byteOffset + 48);
  };
  assert.deepEqual([...readWav(wav(16000))], [.5, 0]);
  assert.throws(() => readWav(wav(44100)));
});
test("sound is slowed to 16,000 samples per second, the same for any cut into pieces", () => {
  for (const rate of [44100, 48000, 8000]) {
    const tone = f => Float32Array.from({ length: rate }, (_, i) => Math.sin(2 * Math.PI * f * i / rate));
    const whole = resampler(rate)(tone(1000)), cut = resampler(rate), parts = [];
    for (let i = 0; i < rate; i += 128) parts.push(...cut(tone(1000).subarray(i, i + 128)));
    assert.deepEqual(parts, [...whole]);
    assert.ok(whole.length > 15900 && whole.length <= 16000);
    for (let i = 200; i < 15800; i++) assert.ok(Math.abs(whole[i] - Math.sin(2 * Math.PI * 1000 * i / 16000)) < .002);
    if (rate > 16000) assert.ok(resampler(rate)(tone(11000)).slice(200, 15800).every(x => Math.abs(x) < .002));   // too high: removed
  }
});
test("rows without a new sound at the end", () => {
  const rows = k => k.map(k => [0, 1, 2].map(i => +(i === k)));
  assert.equal(still(rows([0, 1, 0, 0])), 2);
  assert.equal(still(rows([0, 1, 1, 0])), 2);
  assert.equal(still(rows([0, 1, 2])), 0);
  assert.equal(still([]), 0);
});

// engine.js with a stand-in for the model. Its answer depends on all the sound and on its own memory, so a wrong column changes it.
async function withStandIn() {
  const litert = `
    export class Tensor {
      constructor(d, shape) { this.d = d; this.type = { layout: { dimensions: shape } }; }
      async data() { return Float32Array.from(this.d); }
      delete() {}
    }
    export const loadLiteRt = async () => {};
    const mix = (d, h) => { for (const x of d) h = Math.imul(h ^ Math.round(x * 1e6), 16777619); return h >>> 0; };
    export const loadAndCompile = async file => file[0] ? {
      run: async ([x]) => [new Tensor(Float32Array.from({ length: 80 * 55 }, (_, i) => x.d[i * 7 % x.d.length] + x.d[i]), [1, 80, 55])],
    } : {
      getInputDetails: () => [{ dtype: "float32", shape: [1, 80, 57] }, { dtype: "float32", shape: [1, 1] }],
      run: async ([x, memory]) => {
        const h = mix(x.d, mix(memory.d, 7)), scores = new Float32Array(13 * 5);
        for (let t = 0; t < 13; t++) scores[t * 5 + [0, 0, 2, 3, 4][(h >>> 2 * t) % 5]] = 9;
        return Array.from({ length: 13 }, (_, i) => i === 4 ? new Tensor(scores, [1, 13, 5]) : new Tensor([h % 1000], [1, 1]));
      },
    };`;
  const module = code => `data:text/javascript,${encodeURIComponent(code)}`;
  const engine = await import(module(fs.readFileSync(new URL("engine.js", import.meta.url), "utf8").replace("@litertjs/core", module(litert))));
  const vocab = JSON.stringify({ phonemes: { "[PAD]": 0, "[EOS]": 1, a: 2, b: 3, cc: 4 } }), old = globalThis.caches;
  globalThis.caches = { open: async () => ({ match: async url => new Response(url.endsWith(".json") ? vocab : url.includes("processor") ? "\x01" : "\0") }) };
  try { await engine.load(1); } finally { globalThis.caches = old; }
  return engine;
}
const sound = n => Float32Array.from({ length: n }, (_, i) => Math.sin(i * i % 1009));
const names = ["", "a", "b", "cc"], plain = r => ({ ...r, scores: [...r.scores] });
test("live listening gives the same as the whole recording, and an earlier answer never changes", async () => {
  const { listen, listener } = await withStandIn();
  for (const n of [0, 1, 8559, 8560, 16880, 100000]) {
    const audio = sound(n), l = listener(), answers = [];
    for (let i = 0; i < n; i += 9000) { const r = await l.push(audio.subarray(i, i + 9000)); answers.push([r, plain(r)]); }
    const end = await l.end();
    answers.push([end, plain(await listen(audio))]);
    for (const [r, then] of answers) {
      assert.deepEqual(plain(r), then);
      const rows = Array.from({ length: r.frames }, (_, t) => then.scores.slice(t * 4, t * 4 + 4));
      assert.equal(then.scores.length, r.frames * 4);
      assert.deepEqual([r.text, r.when, r.still], [transcript(rows, names), when(rows, names), still(rows)]);
    }
    assert.deepEqual(structuredClone(end), { ...end });       // measure.js takes the answer out of the page
  }
});
test("a longer recording is not copied or read again for every piece", async () => {
  const { listener } = await withStandIn(), l = listener(), { slice } = Float32Array.prototype, { max } = Math;
  let copied = 0, read = 0;
  Float32Array.prototype.slice = function (...a) { const r = slice.apply(this, a); copied += r.length; return r; };
  Math.max = (...a) => { read++; return max(...a); };
  try {
    await l.push(sound(60 * 8320));
    assert.ok(copied < 60 * 8320, `${copied} numbers copied`);
    read = 0;
    await l.push(sound(8320));
    assert.ok(read < 60, `${read} rows read for one more piece`);     // 13 new rows, about 780 old ones
  } finally { Float32Array.prototype.slice = slice; Math.max = max; }
});
