import test from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import { join, live } from "./follow.js";
import { find, tracker } from "./place.js";

const suras = JSON.parse(readFileSync(new URL("./ayat.json", import.meta.url), "utf8"));
const page = join(suras.filter(s => s.number >= 100 && s.number <= 103).flatMap(s => s.ayat));
const first = w => page.word.indexOf(w), pairs = (a, b) => [...page.want.slice(a, b)].map((c, i) => [c, page.vowels[a + i]]);
function recite(...parts) {
  const t = tracker(page, live), said = [];
  let r;
  for (const x of parts.flatMap(([a, b]) => pairs(first(a), first(b)))) { said.push(x); r = t.hear([...said]); }
  return r;
}

test("finds the place from anywhere on the page, and never a wrong one", () => {
  for (let w = 0; w < page.words.length - 6; w++) for (let n = 1; n <= 14; n++) {
    const at = find(page.want, page.want.slice(first(w), first(w) + n));
    assert.ok(at === null || at === first(w) + n);
  }
});
test("waits when a phrase is there twice", () => {
  assert.equal(find("سمعنكتبقلدرجسمعنكتبف", "سمعنكتب"), null);
  assert.equal(find("سمعنكتبقلدرجسمعنكتبف", "سمعنكتبقل"), 9);
});
test("colours only what was recited, from the middle of the page", () => {
  const { colours, jumps } = recite([30, 40]);
  assert.deepEqual([...colours].sort((a, b) => a[0] - b[0]), Array.from({ length: 10 }, (_, i) => [30 + i, true]));
  assert.equal(jumps.length, 0);
});
test("notices a jump", () => {
  const { jumps, place } = recite([10, 20], [50, 60]);
  assert.equal(jumps.length, 1);
  assert.equal(place, first(60));
});
