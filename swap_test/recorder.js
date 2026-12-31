// The microphone, WAV and zip code shared by all recording pages. build.py copies it into each page.
// Raw samples, not MediaRecorder: its lossy compression could blur saad and seen.
const WORKLET = `registerProcessor("tap", class extends AudioWorkletProcessor {
  process(inputs) { if (inputs[0][0]) this.port.postMessage(inputs[0][0].slice()); return true; }
});`;
async function openMic(hear) {      // hear(samples) is called for every small piece of sound
  // Turn off the browser's clean-up filters, because they change the sound.
  const stream = await navigator.mediaDevices.getUserMedia({audio:{
    channelCount:1, echoCancellation:false, noiseSuppression:false, autoGainControl:false}});
  const ctx = new AudioContext(), parts = [];
  let arrived;
  const sound = new Promise(r => { arrived = r; });
  try {
    // A data: address, because blob: addresses are refused when the page is a local file.
    await ctx.audioWorklet.addModule("data:text/javascript," + encodeURIComponent(WORKLET));
    const tap = new AudioWorkletNode(ctx, "tap");
    tap.port.onmessage = e => {
      parts.push(e.data);
      if (hear) hear(e.data);
      if (e.data.some(x => x)) arrived();
    };
    ctx.createMediaStreamSource(stream).connect(tap).connect(ctx.destination);
    await ctx.resume();             // some phones start it paused
    // A microphone can need almost half a second to wake up. Until then the page must not say "recording",
    // or the first letter is lost. After 3 seconds we go on, and closeMic reports a silent clip.
    await Promise.race([sound, new Promise(r => setTimeout(r, 3000))]);
  } catch (e) { stream.getTracks().forEach(t => t.stop()); ctx.close(); throw e; }
  return {stream, ctx, parts};
}
function problem(code, text) { return Object.assign(new Error(text), {code}); }
async function closeMic({stream, ctx, parts}) {
  await new Promise(r => setTimeout(r, 150));   // let the last sound arrive
  stream.getTracks().forEach(t => t.stop());
  const rate = ctx.sampleRate;
  await ctx.close();
  const n = parts.reduce((s, p) => s + p.length, 0);
  if (n < rate * 0.3) throw problem("short", "That was too short. Please record it again.");
  const raw = new Float32Array(n);
  let o = 0; for (const p of parts) { raw.set(p, o); o += p.length; }
  // Speech models expect 16,000 samples per second.
  const off = new OfflineAudioContext(1, Math.ceil(n * 16000 / rate), 16000);
  const buf = off.createBuffer(1, n, rate); buf.copyToChannel(raw, 0);
  const src = off.createBufferSource(); src.buffer = buf; src.connect(off.destination); src.start();
  const pcm = (await off.startRendering()).getChannelData(0);
  let peak = 0; for (const x of pcm) peak = Math.max(peak, Math.abs(x));
  if (peak < 0.02) throw problem("silent", "Almost silent, so I didn't keep it. Check the microphone.");
  return {bytes: wav(pcm), peak};
}
function wav(pcm) {
  const b = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const str = (p, s) => [...s].forEach((c, i) => b.setUint8(p + i, c.charCodeAt(0)));
  str(0, "RIFF"); b.setUint32(4, 36 + pcm.length * 2, true); str(8, "WAVEfmt ");
  b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
  b.setUint32(24, 16000, true); b.setUint32(28, 32000, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true);
  str(36, "data"); b.setUint32(40, pcm.length * 2, true);
  pcm.forEach((x, i) => b.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  return new Uint8Array(b.buffer);
}
// The usual table of 256 values. Going bit by bit froze slow phones for seconds when Send was pressed.
const CRC = Int32Array.from({length: 256}, (_, c) => { for (let k = 0; k < 8; k++) c = c >>> 1 ^ (c & 1 ? 0xEDB88320 : 0); return c; });
function crc32(bytes) {
  let c = ~0;
  for (let i = 0; i < bytes.length; i++) c = c >>> 8 ^ CRC[(c ^ bytes[i]) & 255];
  return ~c >>> 0;
}
function zip(files) {               // plain zip with no compression
  const enc = new TextEncoder(), body = [], dir = [];
  let pos = 0;
  for (const [name, data] of files) {
    const n = enc.encode(name), h = new DataView(new ArrayBuffer(26));
    h.setUint16(0, 20, true); h.setUint16(8, 0x21, true);   // date field: 1 Jan 1980
    h.setUint32(10, crc32(data), true); h.setUint32(14, data.length, true); h.setUint32(18, data.length, true);
    h.setUint16(22, n.length, true);
    const common = new Uint8Array(h.buffer), tail = new DataView(new ArrayBuffer(14));
    tail.setUint32(10, pos, true);
    body.push(new Uint8Array([80,75,3,4]), common, n, data);
    dir.push(new Uint8Array([80,75,1,2,20,0]), common, new Uint8Array(tail.buffer), n);
    pos += 30 + n.length + data.length;
  }
  const size = dir.reduce((s, p) => s + p.length, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
  end.setUint32(12, size, true); end.setUint32(16, pos, true);
  return new Blob([...body, ...dir, end.buffer], {type:"application/zip"});
}
