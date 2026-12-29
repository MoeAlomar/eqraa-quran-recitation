// Runs the model inside the browser, on the processor (WebAssembly).
// The same steps as fast_test/run_fastconformer.py, so the two can be compared.
// Sizes come from the model's LITERT_STREAMING.md (Quran Muaalem, by obadx, QML 1.1).
import { loadLiteRt, loadAndCompile, Tensor } from "@litertjs/core";

const HOP = 160, FRONT = 120;               // samples per spectrogram column; zeros before each piece
const PIECE = 8560, STEP = 8320;            // samples per piece; samples between the starts of two pieces
const COLUMNS = 55, BANDS = 80;             // what the spectrogram step returns for one piece
const FIRST = 49, NEW = 52, OVERLAP = 5;    // columns: in the first model step; new in later ones; repeated
const WIDTH = NEW + OVERLAP;                // columns per model step
const PHONEMES = 4, CACHES = 12;            // places in the model's list of outputs

let processor, model, symbols;

// Keep the big files in the browser, so the next visit doesn't download them.
async function getFile(url) {
  const store = await caches.open("eqraa-model-6fe7b3ad");
  let r = await store.match(url);
  if (!r) {
    r = await fetch(url);
    if (!r.ok) throw new Error(`Could not get ${url}`);
    await store.put(url, r.clone());
  }
  return new Uint8Array(await r.arrayBuffer());
}

export async function load(threads) {
  if (threads > 1 && !crossOriginIsolated) throw new Error("This server does not allow threads.");
  const names = ["vocab.json", "fastconformer_streaming_processor_f32.tflite", "fastconformer_streaming_int8.tflite"];
  const [files] = await Promise.all([
    Promise.all(names.map(n => getFile(`/model/${n}`))),
    loadLiteRt("/node_modules/@litertjs/core/wasm/", { threads: threads > 1 })]);
  symbols = symbolsInOrder(JSON.parse(new TextDecoder().decode(files[0])));
  processor = await loadAndCompile(files[1], { accelerator: "wasm", cpuOptions: { numThreads: 1 } });
  model = await loadAndCompile(files[2], { accelerator: "wasm", cpuOptions: { numThreads: threads } });
}

export function symbolsInOrder(vocab) {
  const s = Object.entries(vocab.phonemes).sort((a, b) => a[1] - b[1]).map(e => e[0]);
  if (s[0] !== "[PAD]" || s[1] !== "[EOS]") throw new Error("Unexpected vocab.json");
  return ["", ...s.slice(2)];
}

export function readWav(buffer) {           // 16 kHz, mono, 16-bit, as record.html saves it
  const d = new DataView(buffer), tag = p => String.fromCharCode(...new Uint8Array(buffer, p, 4));
  let p = 12, format = false;
  while (p + 8 <= d.byteLength) {
    const size = d.getUint32(p + 4, true);
    if (tag(p) === "fmt ")
      format = d.getUint16(p + 10, true) === 1 && d.getUint32(p + 12, true) === 16000 && d.getUint16(p + 22, true) === 16;
    if (tag(p) === "data") {
      if (!format) break;
      const n = Math.min(size, d.byteLength - p - 8) >> 1;
      return Float32Array.from({ length: n }, (_, i) => d.getInt16(p + 8 + i * 2, true) / 32768);
    }
    p += 8 + size + size % 2;
  }
  throw new Error("Need a WAV file with 16,000 samples per second, 1 channel, 16 bits.");
}

// Run one model step. The runtime does not free memory by itself, so we do.
async function run(net, inputs) {
  try { return await net.run(inputs); }
  finally { inputs.forEach(t => t.delete()); }
}

// 80 bands, one column every 10 ms. Returned column by column.
async function spectrogram(audio) {
  const n = Math.max(1, Math.floor((audio.length - PIECE) / STEP) + 2), columns = [];
  for (let i = 0; i < n; i++) {
    const x = new Float32Array(FRONT + PIECE);
    x.set(audio.subarray(i * STEP, i * STEP + PIECE), FRONT);
    const out = await run(processor, [new Tensor(x, [1, x.length]), new Tensor(Int32Array.of(x.length), [1])]);
    const mel = await out[0].data();
    // Columns at the edges of a piece are incomplete. The next piece has them whole.
    for (let t = i ? 2 : 0; t < COLUMNS - (i === 0 || i < n - 1 ? 1 : 0); t++)
      columns.push(Float32Array.from({ length: BANDS }, (_, b) => mel[b * COLUMNS + t]));
    out.forEach(t => t.delete());
  }
  return columns.slice(0, Math.floor((audio.length + FRONT) / HOP) + 1);
}

// Natural-log probabilities, with the extra [EOS] symbol counted as blank.
export function dropEos(row) {
  const top = Math.max(...row), p = Array.from(row, x => Math.exp(x - top));
  const all = Math.log(p.reduce((a, b) => a + b, 0)), lp = Array.from(row, x => x - top - all);
  return [lp[0] + Math.log1p(Math.exp(lp[1] - lp[0])), ...lp.slice(2)];
}

// audio -> {scores, frames, text}. One row of scores per 40 ms.
export async function listen(audio) {
  const mel = await spectrogram(audio), rows = [];
  const zeros = d => new Tensor(d.dtype === "int32" ? new Int32Array(d.shape.reduce((a, b) => a * b))
    : new Float32Array(d.shape.reduce((a, b) => a * b)), Array.from(d.shape));
  let caches = model.getInputDetails().slice(1).map(zeros);   // the model's memory, empty at first
  for (let s = 0; s < mel.length; s = s ? s + NEW : FIRST - OVERLAP) {
    const x = new Float32Array(BANDS * WIDTH), before = s ? 0 : WIDTH - FIRST;
    for (let t = before; t < WIDTH && s + t - before < mel.length; t++)
      for (let b = 0; b < BANDS; b++) x[b * WIDTH + t] = mel[s + t - before][b];
    const out = await run(model, [new Tensor(x, [1, BANDS, WIDTH]), ...caches]);
    const scores = await out[PHONEMES].data(), size = out[PHONEMES].type.layout.dimensions[2];
    for (let t = 0; t < scores.length; t += size) rows.push(dropEos(scores.slice(t, t + size)));
    caches = out.slice(CACHES);
    out.slice(0, CACHES).forEach(t => t.delete());
  }
  caches.forEach(t => t.delete());
  // The last step is padded. Keep only the rows that cover real sound.
  rows.length = Math.floor((Math.floor(mel.length / 2) + 1) / 2) + 1;
  return { scores: Float32Array.from(rows.flat()), frames: rows.length, text: transcript(rows) };
}

export function transcript(rows, names = symbols) {
  const best = rows.map(r => r.indexOf(Math.max(...r)));
  return best.map((k, t) => k && k !== best[t - 1] ? names[k] : "").join("");
}
