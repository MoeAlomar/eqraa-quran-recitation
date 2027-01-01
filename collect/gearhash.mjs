// Takes the place of the package gearhash-jit on Cloudflare (see "alias" in wrangler.jsonc). That package builds WebAssembly while
// it runs, and Cloudflare doesn't allow that. The same sum in plain JavaScript: hash = hash * 2 + TABLE[byte], in 64 bits, as two halves.
import { GEAR_TABLE } from "./node_modules/gearhash-jit/dist/esm/table.js";

const LOW = Uint32Array.from(GEAR_TABLE, n => Number(n & 0xffffffffn)), HIGH = Uint32Array.from(GEAR_TABLE, n => Number(n >> 32n));

export class Hasher {
  constructor(mask) { this.maskLow = Number(mask & 0xffffffffn) | 0; this.maskHigh = Number(mask >> 32n) | 0; this.resetHash(); }
  resetHash() { this.low = this.high = 0; }
  // Where the first place to cut is, counted from 1, or -1. The hash goes on from the last call.
  nextMatch(bytes) {
    const { maskLow, maskHigh } = this;
    let { low, high } = this, found = -1;
    for (let i = 0; i < bytes.length; i++) {
      const sum = ((low << 1) >>> 0) + LOW[bytes[i]];
      high = ((high << 1) + (low >>> 31) + HIGH[bytes[i]] + (sum > 0xffffffff ? 1 : 0)) | 0;
      low = sum | 0;
      if (!(high & maskHigh) && !(low & maskLow)) { found = i + 1; break; }
    }
    this.low = low; this.high = high;
    return found;
  }
}
