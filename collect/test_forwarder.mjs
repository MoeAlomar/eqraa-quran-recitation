// node --test collect/test_forwarder.mjs
import { test } from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
const code = readFileSync(new URL("forwarder.js", import.meta.url), "utf8");
const worker = (await import("data:text/javascript;base64," + Buffer.from(code).toString("base64"))).default;
const env = { SERVER: "8090-abc.example.com" };
const visit = async (address, options, server) => {
  let seen;
  const real = globalThis.fetch;
  globalThis.fetch = async r => { seen = r; return server(r); };
  try { return [await worker.fetch(new Request(address, options), env), seen]; } finally { globalThis.fetch = real; }
};

test("a visit reaches the server with the same path, and its answer comes back", async () => {
  const [answer, seen] = await visit("https://eqraa.website/counts?a=1", {}, () => new Response("hi", { status: 409 }));
  assert.equal(seen.url, "https://8090-abc.example.com/counts?a=1");
  assert.equal(answer.status, 409);
  assert.equal(await answer.text(), "hi");
});
test("an upload arrives whole", async () => {
  const body = new Uint8Array(3e6).map((_, i) => i % 251);
  const [answer] = await visit("https://eqraa.website/upload", { method: "POST", body, headers: { "X-Test": "1" } }, async r => {
    assert.equal(r.method, "POST");
    assert.equal(r.headers.get("X-Test"), "1");
    assert.deepEqual(new Uint8Array(await r.arrayBuffer()), body);
    return new Response("ok");
  });
  assert.equal(answer.status, 200);
});
test("http and www go to the one https address", async () => {
  for (const from of ["http://eqraa.website/", "https://www.eqraa.website/", "http://www.eqraa.website/"]) {
    const [answer, seen] = await visit(from, {}, () => assert.fail());
    assert.equal(answer.status, 301);
    assert.equal(answer.headers.get("Location"), "https://eqraa.website/");
    assert.equal(seen, undefined);
  }
});
test("a sleeping server shows a short page, and an upload gets an error", async () => {
  for (const server of [() => { throw new Error("down"); }, () => new Response("bad", { status: 502 })]) {
    const [page] = await visit("https://eqraa.website/", {}, server);
    assert.equal(page.status, 503);
    assert.match(await page.text(), /بعد قليل/);
    const [upload] = await visit("https://eqraa.website/upload", { method: "POST", body: "x" }, server);
    assert.ok(upload.status >= 500);
  }
});
