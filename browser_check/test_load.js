// node --test browser_check/test_load.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

// engine.js with a stand-in for the runtime. `refuses`: which numbers of threads it can't start with.
async function start(threads, refuses) {
  const module = code => `data:text/javascript,${encodeURIComponent(code)}`;
  const runtime = `// ${threads} ${refuses}
    export class Tensor {}
    export const asked = [], compiled = [];
    export async function loadLiteRt(path, { threads }) { asked.push(threads); if (${JSON.stringify(refuses)}.includes(threads)) throw new Error("refused"); }
    export async function loadAndCompile(file, { cpuOptions }) { compiled.push(cpuOptions.numThreads); }`;
  const engine = fs.readFileSync(new URL("engine.js", import.meta.url), "utf8").replace("@litertjs/core", module(runtime));
  const { load } = await import(module(engine)), { asked, compiled } = await import(module(runtime));
  globalThis.crossOriginIsolated = true;
  globalThis.caches = { open: async () => ({ match: async () => new Response('{"phonemes":{"[PAD]":0,"[EOS]":1}}') }) };
  try { return { used: await load(threads).catch(e => e.message), asked, compiled }; }
  finally { delete globalThis.caches; delete globalThis.crossOriginIsolated; }
}

test("a browser that can't use several threads gets one", async () => {
  assert.deepEqual(await start(4, [true]), { used: 1, asked: [true, false], compiled: [1, 1] });
});
test("a browser that can use them keeps them", async () => {
  assert.deepEqual(await start(4, []), { used: 4, asked: [true], compiled: [1, 4] });
});
test("if one thread doesn't work either, the page says so", async () => {
  assert.deepEqual(await start(4, [true, false]), { used: "refused", asked: [true, false], compiled: [] });
  assert.deepEqual(await start(1, [false]), { used: "refused", asked: [false], compiled: [] });
});
