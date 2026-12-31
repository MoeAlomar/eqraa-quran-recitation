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
const RUNTIME = "/litertjs-2.6.0/core/wasm/";

let processor, model, symbols;
let reached = false;                        // has anything at all been downloaded since the page opened?

// Download a file. A connection that is lost, or silent for `silence` ms, goes on where it stopped: up to 8 tries without 1 MB more,
// or 4 (about 7 seconds) if this page never got anything, because then the server is probably down.
// Without the exact same file on the server (its ETag), or if the server can't send a part, it starts again. So two versions never mix.
async function download(url, silence, wait) {
  let data = new Uint8Array(0), at = 0, size, tag, furthest = 0, tries = 0;
  while (at !== size) {
    const stop = new AbortController();
    let timer;
    const alive = () => { clearTimeout(timer); timer = setTimeout(() => stop.abort(), silence); };
    try {
      alive();
      if (!tag) at = 0;
      const r = await fetch(url, { signal: stop.signal, headers: at ? { Range: `bytes=${at}-`, "If-Range": tag } : {} });
      const goesOn = r.status === 206 && r.headers.get("etag") === tag && r.headers.get("content-range") === `bytes ${at}-${size - 1}/${size}`;
      if (r.status !== 200 && !goesOn) {
        if (r.ok || r.status === 416) tag = null;                // a part that doesn't fit ours: start again
        else if (r.status < 500 && r.status !== 408 && r.status !== 429) tries = Infinity;       // e.g. no such file: trying again won't help
        throw new Error(r.status);
      }
      if (!goesOn) {
        const packed = r.headers.get("content-encoding"), length = r.headers.get("content-length");      // packed: the length is another one
        at = 0;
        size = packed || !length ? undefined : +length;
        tag = size && /^"/.test(r.headers.get("etag")) ? r.headers.get("etag") : null;                   // not a weak one (W/)
        if (size > data.length) data = new Uint8Array(size);
      }
      for (const from = r.body.getReader(); ;) {
        const { done, value } = await from.read();
        if (done) break;
        alive();
        reached = true;
        if (at + value.length > data.length) {                   // only when the length wasn't known
          const more = new Uint8Array(2 * (at + value.length));
          more.set(data.subarray(0, at));
          data = more;
        }
        data.set(value, at);
        at += value.length;
        if (at >= furthest + (1 << 20)) { furthest = at; tries = 0; }
      }
      size ??= at;
      if (at !== size) throw new Error("cut");
    } catch {
      clearTimeout(timer);
      stop.abort();
      if (at === size) break;                                    // cut after the last byte
      if (++tries >= (reached ? 8 : 4)) throw new Error(`Could not get ${url}`);
      // Wait 1, 2, 4, 8, then 15 seconds; a minute if the device says it is offline. When it is back, go on at once.
      const pause = navigator.onLine === false ? 60 * wait : Math.min(15, 2 ** (tries - 1)) * wait;
      await new Promise(go => {
        const end = () => { clearTimeout(timer); globalThis.removeEventListener?.("online", end); go(); };
        timer = setTimeout(end, pause);
        globalThis.addEventListener?.("online", end);
      });
    }
    clearTimeout(timer);
  }
  return data.subarray(0, at);
}

// Keep the big files in the browser, so the next visit doesn't download them. If the browser won't keep them, the page still works.
export async function getFile(url, silence = 20000, wait = 1000) {
  let store;
  try {
    store = await caches.open("eqraa-model-6fe7b3ad");
    const old = await store.match(url);
    if (old) return new Uint8Array(await old.arrayBuffer());
  } catch {}
  const data = await download(url, silence, wait);
  // Hand it over in small pieces, because Response(data) would copy it all in memory. Some browsers may only accept that one.
  let n = 0;
  const pieces = new ReadableStream({ pull(to) { if (n < data.length) to.enqueue(data.subarray(n, n += 1 << 20)); else to.close(); } });
  await store?.put(url, new Response(pieces)).catch(e => e.name === "QuotaExceededError" || store.put(url, new Response(data))).catch(() => {});
  return data;
}

// Returns how many threads are really used.
export async function load(threads) {
  if (threads > 1 && !crossOriginIsolated) throw new Error("This server does not allow threads.");
  const names = ["vocab.json", "fastconformer_streaming_processor_f32.tflite", "fastconformer_streaming_int8.tflite"];
  // The runtime would first ask for the graphics chip and wait for it, though our model never uses it. So hide it.
  Object.defineProperty(navigator, "gpu", { value: undefined, configurable: true });
  const [files] = await Promise.all([
    Promise.all(names.map(n => getFile(`/model/${n}`))),
    loadLiteRt(RUNTIME, { threads: threads > 1 }).catch(e => {
      if (threads === 1) throw e;
      threads = 1;                          // the runtime refuses several threads in some browsers, such as older iPhones
      return loadLiteRt(RUNTIME, { threads: false });
    })]);
  symbols = symbolsInOrder(JSON.parse(new TextDecoder().decode(files[0])));
  processor = await loadAndCompile(files[1], { accelerator: "wasm", cpuOptions: { numThreads: 1 } });
  model = await loadAndCompile(files[2], { accelerator: "wasm", cpuOptions: { numThreads: threads } });
  return threads;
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

// 80 bands, one column every 10 ms. `i`: which piece it is. Columns at the edges of a piece are incomplete, and the next
// piece has them whole.
async function spectrogram(piece, i, last) {
  const x = new Float32Array(FRONT + PIECE), columns = [];
  x.set(piece, FRONT);
  const out = await run(processor, [new Tensor(x, [1, x.length]), new Tensor(Int32Array.of(x.length), [1])]);
  const mel = await out[0].data();
  for (let t = i ? 2 : 0; t < COLUMNS - (i && last ? 0 : 1); t++)
    columns.push(Float32Array.from({ length: BANDS }, (_, b) => mel[b * COLUMNS + t]));
  out.forEach(t => t.delete());
  return columns;
}

// Natural-log probabilities, with the extra [EOS] symbol counted as blank.
export function dropEos(row) {
  const top = Math.max(...row), p = Array.from(row, x => Math.exp(x - top));
  const all = Math.log(p.reduce((a, b) => a + b, 0)), lp = Array.from(row, x => x - top - all);
  return [lp[0] + Math.log1p(Math.exp(lp[1] - lp[0])), ...lp.slice(2)];
}

// Listen while someone is still speaking. push(samples) and end() must be awaited one at a time. Both return
// {scores, frames, text, when, still}, with one row of scores per 40 ms, for everything that could be heard so far.
// `scores` is put together only when it is read, because live listening never needs it.
export function listener() {
  const zeros = d => new Tensor(d.dtype === "int32" ? new Int32Array(d.shape.reduce((a, b) => a * b))
    : new Float32Array(d.shape.reduce((a, b) => a * b)), Array.from(d.shape));
  let caches = model.getInputDetails().slice(1).map(zeros);   // the model's memory, empty at first
  let waiting = new Float32Array(0), total = 0, pieces = 0, next = 0;   // next: the first column of the next model step
  const mel = [], rows = [], best = [];       // best: the number of the strongest symbol in each row
  async function step() {
    const s = next, x = new Float32Array(BANDS * WIDTH), before = s ? 0 : WIDTH - FIRST;
    for (let t = before; t < WIDTH && s + t - before < mel.length; t++)
      for (let b = 0; b < BANDS; b++) x[b * WIDTH + t] = mel[s + t - before][b];
    const out = await run(model, [new Tensor(x, [1, BANDS, WIDTH]), ...caches]);
    const scores = await out[PHONEMES].data(), size = out[PHONEMES].type.layout.dimensions[2];
    for (let t = 0; t < scores.length; t += size) {
      const row = dropEos(scores.slice(t, t + size));
      rows.push(row); best.push(top(row));
    }
    caches = out.slice(CACHES);
    out.slice(0, CACHES).forEach(t => t.delete());
    next = s ? s + NEW : FIRST - OVERLAP;
    mel.fill(null, s, next);                  // no later step needs these columns
  }
  const result = (n = rows.length) => {       // the first n rows. Nothing in it changes when more sound comes
    const b = best.slice(0, n);
    return { get scores() { return Float32Array.from(rows.slice(0, n).flat()); }, frames: n, text: textOf(b), when: whenOf(b), still: stillOf(b) };
  };
  return {
    async push(audio) {
      const all = new Float32Array(waiting.length + audio.length);
      all.set(waiting); all.set(audio, waiting.length);
      waiting = all; total += audio.length;
      while (waiting.length >= PIECE) {
        mel.push(...await spectrogram(waiting.subarray(0, PIECE), pieces++, false));
        waiting = waiting.subarray(STEP);       // not a copy, or a long recording is copied once for each of its pieces
        while (next + (next ? WIDTH : FIRST) <= mel.length) await step();
      }
      waiting = waiting.slice();                // so the sound before it can be freed
      return result();
    },
    async end() {
      mel.push(...await spectrogram(waiting, pieces, true));
      mel.length = Math.min(mel.length, Math.floor((total + FRONT) / HOP) + 1);
      while (next < mel.length) await step();
      caches.forEach(t => t.delete());
      // The last step is padded. Keep only the rows that cover real sound.
      return result(Math.floor((Math.floor(mel.length / 2) + 1) / 2) + 1);
    },
    close() { caches.forEach(t => t.delete()); },     // instead of end(), when the rest isn't needed
  };
}

// audio -> {scores, frames, text}, for a whole recording.
export async function listen(audio) {
  const l = listener();
  await l.push(audio);
  return l.end();
}

const top = r => r.indexOf(Math.max(...r));
// How many rows at the end brought no new sound (40 ms each).
export const still = rows => stillOf(rows.map(top));
function stillOf(best) {
  let k = best.length;
  while (k && (!best[k - 1] || (k > 1 && best[k - 1] === best[k - 2]))) k--;
  return best.length - k;
}

// The microphone's speed -> 16,000 samples per second, piece by piece. Returns a function: samples -> samples.
// Every new sample is a weighted average of its neighbours, so sounds too high for the new speed don't fold back as noise.
export function resampler(rate, to = 16000) {
  if (rate === to) return x => x;
  const ratio = rate / to, half = Math.ceil(24 * Math.max(1, ratio)), cut = 0.95 * Math.min(1, 1 / ratio), weights = new Map();
  const weightsAt = f => {
    const w = Float32Array.from({ length: 2 * half }, (_, j) => {
      const x = j - half + 1 - f, a = Math.PI * cut * x;
      return Math.abs(x) >= half ? 0 : cut * (a ? Math.sin(a) / a : 1) * (0.5 + 0.5 * Math.cos(Math.PI * x / half));
    });
    const sum = w.reduce((a, b) => a + b);
    return w.map(x => x / sum);
  };
  let old = new Float32Array(half - 1), first = 1 - half, n = 0;     // first: the place of old[0] in the whole recording
  return audio => {
    const x = new Float32Array(old.length + audio.length), out = [];
    x.set(old); x.set(audio, old.length);
    for (; ; n++) {
      const i = Math.floor(n * rate / to), key = n * rate % to, p = i - half + 1 - first;
      if (p + 2 * half > x.length) { old = x.slice(p); first += p; return Float32Array.from(out); }
      if (!weights.has(key)) weights.set(key, weightsAt(key / to));
      const w = weights.get(key);
      let s = 0;
      for (let j = 0; j < w.length; j++) s += w[j] * x[p + j];
      out.push(s);
    }
  };
}

// For every sign of the transcript: the first and the last row where it was heard.
export const when = (rows, names) => whenOf(rows.map(top), names);
function whenOf(best, names = symbols) {
  const out = [];
  best.forEach((k, t) => {
    if (k && k !== best[t - 1]) for (const _ of names[k]) out.push([t, t]);
    else if (k) for (let i = 1; i <= [...names[k]].length; i++) out.at(-i)[1] = t;
  });
  return out;
}

export const transcript = (rows, names) => textOf(rows.map(top), names);
function textOf(best, names = symbols) {
  return best.map((k, t) => k && k !== best[t - 1] ? names[k] : "").join("");
}
