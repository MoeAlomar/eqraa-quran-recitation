// node --test browser_check/test_engine.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
import { dropEos, readWav, symbolsInOrder, transcript } from "./engine.js";

test("the extra [EOS] symbol is counted as blank", () => {
  const p = dropEos([1, 2, 3, 4].map(Math.log)).map(Math.exp);
  [.3, .3, .4].forEach((x, i) => assert.ok(Math.abs(p[i] - x) < 1e-12));
});
test("transcript merges repeats, and a blank between two keeps both", () => {
  const rows = [0, 1, 1, 0, 1, 2, 2, 0].map(k => [0, 1, 2].map(i => +(i === k)));
  assert.equal(transcript(rows, ["", "a", "b"]), "aab");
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
