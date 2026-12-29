// Get TinyASR's transcript of every clip in a folder.
//
//     git clone https://github.com/dkaraush/tinyasr models/tinyasr
//     git -C models/tinyasr checkout 8bdecc4d2bdd3eb53f3c7961372f8b102ea86dd0
//     node swap_test/run_tinyasr.js recordings/swap scores_tinyasr
//
// Writes transcripts_<folder>.csv with the columns clip,text. Needs only Node.js: TinyASR's own WebAssembly
// file does the work. TinyASR is GPL v3, so its code and model stay in models/, outside git. This script
// only calls the functions that TinyASR lists in include/tinyasr.h.
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

const HOME = fileURLToPath(new URL("../models/tinyasr/", import.meta.url));
const FILES = {   // the version we tested
  "web/tinyasr-relaxed.wasm": "02f5b68c069a71596817992adfdfeb1657e979b39fdb9463c48ecbef7acf1e1d",
  "models/ar.tzf.gz": "5fe1ead077de58c3ad899b9ca8f25bf64797872ca8f8a380d41a8ed927e8cbb4",
  "models/silero_vad.onnx.gz": "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
};
const BEST = 0;   // 0 = the library's own setting for the search, 4, the most accurate one it documents

function read(name) {
  const bytes = fs.readFileSync(HOME + name);
  if (createHash("sha256").update(bytes).digest("hex") !== FILES[name]) throw new Error(`${name} is not the pinned version`);
  return name.endsWith(".gz") ? gunzipSync(bytes) : bytes;
}

function readWav(file) {            // 16 kHz, mono, 16-bit, as record.html saves it
  const b = fs.readFileSync(file);
  for (let p = 12, ok = false; p + 8 <= b.length;) {
    const id = b.toString("latin1", p, p + 4), size = b.readUInt32LE(p + 4), at = p + 8;
    if (id === "fmt ") ok = b.readUInt16LE(at + 2) === 1 && b.readUInt32LE(at + 4) === 16000 && b.readUInt16LE(at + 14) === 16;
    if (id === "data" && ok)
      return Float32Array.from({ length: Math.min(size, b.length - at) >> 1 }, (_, i) => b.readInt16LE(at + i * 2) / 32768);
    p = at + size + size % 2;
  }
  throw new Error(`${file}: need 16,000 samples per second, 1 channel, 16 bits`);
}

const wasm = new WebAssembly.Instance(new WebAssembly.Module(read("web/tinyasr-relaxed.wasm")),
  { env: { now: () => performance.now() / 1000 } }).exports;

// Copy bytes into the module's memory for one call, then free them.
function lend(bytes, use) {
  const p = wasm.tinyasr_alloc(bytes.length);
  new Uint8Array(wasm.memory.buffer, p, bytes.length).set(bytes);
  try { return use(p, bytes.length); } finally { wasm.tinyasr_dealloc(p, bytes.length); }
}
function text(p) {
  const m = new Uint8Array(wasm.memory.buffer);
  return new TextDecoder().decode(m.slice(p, m.indexOf(0, p)));
}
// make(place for the reason, its size) returns 0 when it fails
const orFail = make => lend(new Uint8Array(512), (err, n) => {
  const p = make(err, n);
  if (!p) throw new Error(`TinyASR: ${text(err)}`);
  return p;
});

const model = lend(read("models/ar.tzf.gz"), (a, an) => lend(read("models/silero_vad.onnx.gz"), (v, vn) =>
  orFail((err, n) => wasm.tinyasr_load(a, an, v, vn, err, n))));

function transcribe(audio) {
  const arabic = new TextEncoder().encode("ar\0"), words = [];
  const job = lend(arabic, l => orFail((err, n) => wasm.tinyasr_file_new(model, l, BEST, err, n)));
  lend(new Uint8Array(audio.buffer), p => wasm.tinyasr_file_push(job, p, audio.length));
  wasm.tinyasr_file_finish(job);
  for (let p; (p = wasm.tinyasr_file_next(job));) words.push(...JSON.parse(text(p)).map(w => w.text));
  wasm.tinyasr_file_free(job);
  return words.join(" ");
}

const [wavs, out] = process.argv.slice(2);
if (!out) throw new Error("Use: node swap_test/run_tinyasr.js <folder of WAV files> <output folder>");
const files = fs.readdirSync(wavs).filter(f => f.endsWith(".wav")).sort(), rows = ["clip,text"], speed = [];
if (!files.length) throw new Error(`No WAV files in ${wavs}`);
transcribe(readWav(path.join(wavs, files[0])));       // the first run is slower, so it isn't timed
for (const f of files) {
  const audio = readWav(path.join(wavs, f)), start = performance.now(), heard = transcribe(audio);
  speed.push((performance.now() - start) / (audio.length / 16000));
  rows.push(`${path.basename(f, ".wav")},"${heard.replaceAll('"', '""')}"`);
}
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, `transcripts_${path.basename(path.resolve(wavs))}.csv`), rows.join("\n") + "\n");
speed.sort((a, b) => a - b);
console.log(`${files.length} clips, ${speed[speed.length >> 1].toFixed(1)} ms of computing per second of audio (median, 1 thread)`);
