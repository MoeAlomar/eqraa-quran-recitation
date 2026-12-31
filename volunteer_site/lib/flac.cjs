// A small lossless FLAC encoder for 16 kHz, mono, 16-bit sound. No library, so the page stays one file.
// The samples are rounded exactly as wav() rounds them, so a FLAC clip decodes to the same numbers as the WAV did.
// build.py copies this file into the page; the tests load it in Node.
function flac(pcm) {
  const RATE = 16000, BLOCK = 4096;
  const s = new Int32Array(pcm.length);
  for (let i = 0; i < pcm.length; i++) s[i] = Math.trunc(Math.max(-1, Math.min(1, pcm[i])) * 32767);

  let bytes = new Uint8Array(1 << 16), len = 0, acc = 0, nacc = 0;
  const byte = b => {
    if (len === bytes.length) { const more = new Uint8Array(bytes.length * 2); more.set(bytes); bytes = more; }
    bytes[len++] = b;
  };
  const bits = (v, n) => {            // the low n bits of v, n up to 24 at a time
    while (n > 24) { n -= 24; bits(Math.floor(v / 2 ** n) & 0xFFFFFF, 24); v %= 2 ** n; }
    acc = acc * 2 ** n + (v & (2 ** n - 1)); nacc += n;
    while (nacc >= 8) { nacc -= 8; byte(Math.floor(acc / 2 ** nacc) & 255); acc %= 2 ** nacc; }
  };
  const signed = (v, n) => bits(v < 0 ? v + 2 ** n : v, n);
  const zeros = n => { while (n > 0) { const k = Math.min(n, 24); bits(0, k); n -= k; } };
  const align = () => { if (nacc) bits(0, 8 - nacc); };

  const crc8 = (from, to) => {
    let c = 0;
    for (let i = from; i < to; i++) { c ^= bytes[i]; for (let k = 0; k < 8; k++) c = c & 128 ? (c << 1 ^ 7) & 255 : c << 1 & 255; }
    return c;
  };
  const crc16 = (from, to) => {
    let c = 0;
    for (let i = from; i < to; i++) { c ^= bytes[i] << 8; for (let k = 0; k < 8; k++) c = c & 0x8000 ? (c << 1 ^ 0x8005) & 0xFFFF : c << 1 & 0xFFFF; }
    return c;
  };

  // The stream header: "fLaC" and one STREAMINFO block. Frame sizes and the MD5 sum are left as "unknown".
  [0x66, 0x4C, 0x61, 0x43].forEach(byte);
  bits(1, 1); bits(0, 7); bits(34, 24);
  bits(BLOCK, 16); bits(BLOCK, 16); bits(0, 24); bits(0, 24);
  bits(RATE, 20); bits(0, 3); bits(15, 5);
  bits(Math.floor(s.length / 2 ** 32), 4); bits(s.length % 2 ** 32, 32);
  zeros(128);

  // Residuals of the fixed predictors of order 0 to 4 (FLAC's own, so no coefficients are stored).
  const residual = (x, order) => {
    const r = new Int32Array(x.length - order);
    for (let i = order; i < x.length; i++) {
      const a = x[i], b = x[i - 1], c = x[i - 2], d = x[i - 3], e = x[i - 4];
      r[i - order] = order === 0 ? a : order === 1 ? a - b : order === 2 ? a - 2 * b + c
        : order === 3 ? a - 3 * b + 3 * c - d : a - 4 * b + 6 * c - 4 * d + e;
    }
    return r;
  };
  const fold = v => v >= 0 ? 2 * v : -2 * v - 1;
  // The cheapest Rice parameter for some residuals, and its size in bits.
  function rice(r, from, to) {
    let sum = 0;
    for (let i = from; i < to; i++) sum += fold(r[i]);
    const n = to - from, guess = n && sum > n ? Math.floor(Math.log2(sum / n)) : 0;
    let best = [0, Infinity];
    for (let k = Math.max(0, guess - 1); k <= Math.min(14, guess + 1); k++) {
      let size = n * (k + 1);
      for (let i = from; i < to; i++) size += Math.floor(fold(r[i]) / 2 ** k);
      if (size < best[1]) best = [k, size];
    }
    return best;
  }
  // The cheapest way to split the residuals into 2^p parts, each with its own parameter.
  function plan(r, order, n) {
    let best = null;
    for (let p = 0; p <= 6; p++) {
      const part = n >> p;
      if (part << p !== n || part <= order) break;
      let size = 6, ks = [];
      for (let j = 0; j < 1 << p; j++) {
        const from = j ? j * part - order : 0, to = (j + 1) * part - order, [k, b] = rice(r, from, to);
        ks.push(k); size += 4 + b;
      }
      if (!best || size < best.size) best = {p, ks, size};
    }
    return best;
  }

  for (let start = 0, frame = 0; start < s.length; start += BLOCK, frame++) {
    const x = s.subarray(start, Math.min(start + BLOCK, s.length)), n = x.length, top = len;
    // Frame header: fixed block size, size given at the end, 16 kHz, mono, 16 bits.
    bits(0xFFF8, 16); bits(7, 4); bits(5, 4); bits(0, 4); bits(4, 3); bits(0, 1);
    if (frame < 0x80) bits(frame, 8);                         // the frame number, written like UTF-8
    else if (frame < 0x800) { bits(0xC0 | frame >> 6, 8); bits(0x80 | frame & 63, 8); }
    else { bits(0xE0 | frame >> 12, 8); bits(0x80 | frame >> 6 & 63, 8); bits(0x80 | frame & 63, 8); }
    bits(n - 1, 16);
    bits(crc8(top, len), 8);

    if (x.every(v => v === x[0])) { bits(0, 8); signed(x[0], 16); }   // silence costs two bytes
    else {
      let best = {order: -1, size: 16 * n};                   // verbatim, if nothing beats it
      for (let order = 0; order <= 4 && order < n; order++) {
        const r = residual(x, order), p = plan(r, order, n);
        if (p && 16 * order + p.size < best.size) best = {order, r, p, size: 16 * order + p.size};
      }
      if (best.order < 0) { bits(2, 8); for (const v of x) signed(v, 16); }
      else {
        bits(8 + best.order << 1, 8);                         // SUBFRAME_FIXED of this order, no wasted bits
        for (let i = 0; i < best.order; i++) signed(x[i], 16);
        bits(0, 2); bits(best.p.p, 4);
        const part = n >> best.p.p;
        best.p.ks.forEach((k, j) => {
          bits(k, 4);
          const from = j ? j * part - best.order : 0, to = (j + 1) * part - best.order;
          for (let i = from; i < to; i++) {
            const u = fold(best.r[i]);
            zeros(Math.floor(u / 2 ** k)); bits(1, 1); if (k) bits(u % 2 ** k, k);
          }
        });
      }
    }
    align();
    bits(crc16(top, len), 16);
  }
  return bytes.slice(0, len);
}
if (typeof module === "object") module.exports = {flac};
