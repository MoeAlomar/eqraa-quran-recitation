// node --test browser_check/test_download.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { getFile } from "./engine.js";

// A small server that misbehaves. how(request, n) says what to do with the n-th request: which file, and where to cut it or go silent.
async function serve(how, job) {
  const asked = [], kept = new Map();
  const server = createServer((q, r) => {
    const { file, tag, cut, silent, ranges = true, status, trust, packed } = how(asked.push(q.headers.range ?? "whole"));
    if (status) return r.writeHead(status).end();
    const from = ranges && q.headers.range && (trust || q.headers["if-range"] === tag) ? +/\d+/.exec(q.headers.range) : 0;
    r.writeHead(from ? 206 : 200, { ...(tag && { ETag: tag }), ...(!packed && { "Content-Length": file.length - from }), ...(from && { "Content-Range": `bytes ${from}-${file.length - 1}/${file.length}` }) });
    if (!cut && !silent) return r.end(file.subarray(from));
    r.write(file.subarray(from, cut || silent), () => cut && setTimeout(() => r.destroy(), 20));
  });
  await new Promise(go => server.listen(0, "127.0.0.1", go));
  const url = `http://127.0.0.1:${server.address().port}/model`;
  globalThis.caches = { open: async () => ({ match: async u => kept.get(u)?.clone(), put: async (u, r) => { kept.set(u, new Response(await r.arrayBuffer())); } }) };
  try { await job(() => getFile(url, 200, 5), asked, kept, url); }
  finally { server.closeAllConnections(); server.close(); delete globalThis.caches; }
}
const bytes = (n, k) => Buffer.from(Uint8Array.from({ length: n }, (_, i) => i * k + (i >> 8)));
const A = bytes(300000, 7), B = bytes(250000, 11), C = bytes(350000, 13), same = (x, y) => assert.ok(Buffer.from(x).equals(y));

test("a server that never sends anything is given up sooner", async () => {      // must be the first test: nothing has arrived yet
  await serve(() => ({ status: 503 }), async (get, asked) => { await assert.rejects(get, /Could not get/); assert.equal(asked.length, 4); });
});
test("a download that is cut goes on where it stopped, and is kept", async () => {
  const cuts = { 1: { cut: 100000 }, 2: { status: 503 }, 3: { cut: 200000 } };
  await serve(n => ({ file: A, tag: '"a"', ...cuts[n] }), async (get, asked, kept, url) => {
    same(await get(), A);
    assert.deepEqual(asked, ["whole", "bytes=100000-", "bytes=100000-", "bytes=200000-"]);
    same(await kept.get(url).clone().arrayBuffer(), A);
    same(await get(), A);
    assert.equal(asked.length, 4);                               // the second time it comes from the browser
  });
});
test("a line that goes silent is given up and the download goes on", () =>
  serve(n => ({ file: A, tag: '"a"', silent: n === 1 && 100000 }), async (get, asked) => { same(await get(), A); assert.deepEqual(asked, ["whole", "bytes=100000-"]); }));
test("parts of two versions are never mixed", async () => {
  for (const file of [B, C, bytes(300000, 3)]) for (const trust of [false, true])      // trust: a server that ignores If-Range
    await serve(n => n === 1 ? { file: A, tag: '"a"', cut: 100000 } : { file, tag: '"b"', trust }, async get => same(await get(), file));
});
test("it starts again if the server can't send a part, or doesn't name the version", async () => {
  await serve(n => ({ file: A, tag: '"a"', ranges: false, cut: n === 1 && 100000 }), async get => same(await get(), A));
  for (const tag of [undefined, 'W/"a"'])
    await serve(n => ({ file: A, tag, cut: n === 1 && 100000 }), async (get, asked) => { same(await get(), A); assert.deepEqual(asked, ["whole", "whole"]); });
  await serve(n => ({ file: A, tag: '"a"', packed: true, cut: n === 1 && 100000 }), async (get, asked) => { same(await get(), A); assert.deepEqual(asked, ["whole", "whole"]); });
});
test("it gives up after 8 tries that bring nothing new, and at once if there is no such file", async () => {
  await serve(() => ({ file: A, tag: '"a"', ranges: false, cut: 100000 }), async (get, asked) => { await assert.rejects(get, /Could not get/); assert.equal(asked.length, 8); });
  await serve(() => ({ status: 404 }), async (get, asked) => { await assert.rejects(get, /Could not get/); assert.equal(asked.length, 1); });
  await serve(() => ({ status: 503 }), async (get, asked) => { await assert.rejects(get, /Could not get/); assert.equal(asked.length, 8); });   // the server was there before
  await serve(n => n < 4 ? { status: 503 } : { file: A }, async get => same(await get(), A));
});
test("the file still arrives if the browser won't keep it", () => serve(() => ({ file: A }), async (get, asked) => {
  const full = async () => { throw new DOMException("", "QuotaExceededError"); }, refused = async () => { throw new DOMException("", "SecurityError"); };
  for (const open of [refused, async () => ({ match: async () => {}, put: full }), async () => ({ match: refused, put: refused })]) {
    globalThis.caches = { open };
    same(await get(), A);
  }
  assert.equal(asked.length, 3);
}));
