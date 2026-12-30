// node --test browser_check/test_engine.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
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
