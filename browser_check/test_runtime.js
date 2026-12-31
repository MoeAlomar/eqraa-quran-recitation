// node --test browser_check/test_runtime.js      (needs npm install, not the model)
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const read = f => fs.readFileSync(new URL(f, import.meta.url), "utf8"), version = JSON.parse(read("package.json")).dependencies["@litertjs/core"];

// Browsers keep the runtime for a year. After an update, only a new address makes them get the new one.
test("the version in the runtime's address is the installed one, everywhere", () => {
  for (const p of ["core", "wasm-utils"]) assert.equal(JSON.parse(read("package-lock.json")).packages[`node_modules/@litertjs/${p}`].version, version);
  for (const [f, times] of [["../app/index.html", 2], ["../app/phone.html", 2], ["index.html", 2], ["engine.js", 1], ["../app/Caddyfile", 1], ["../app/host.sh", 1]]) {
    assert.deepEqual(read(f).match(/\/?litertjs-[^/]*\//g).map(x => x.replace(/^\//, "")), Array(times).fill(`litertjs-${version}/`), f);
    assert.ok(!/(?<!browser_check)\/node_modules\/@litertjs/.test(read(f)), `${f}: an address without the version`);
  }
  assert.equal(/^RUNTIME = "(.*?)"/m.exec(read("serve.py"))[1], version);
});
test("Caddy's rule for all files doesn't undo the one for the runtime", () => {
  // A header block that also deletes one (-Server) is applied last, over every other rule.
  const last = /^\theader \{\n(.*?)^\t\}/ms.exec(read("../app/Caddyfile"))[1];
  assert.match(last, /-Server/);
  assert.doesNotMatch(last, /Cache-Control/);
});
