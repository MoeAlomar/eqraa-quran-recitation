// node --test app/test_tajweed.js
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { check, join, pairVowels } from "./follow.js";
import { notes, units } from "./tajweed.js";
const { full, plain } = JSON.parse(readFileSync(new URL("tajweed_cases.json", import.meta.url)));
const suras = JSON.parse(readFileSync(new URL("ayat.json", import.meta.url)));
const ayah = key => { const [s, a] = key.split(":"); return join([suras.find(x => x.number === +s).ayat[a - 1]]); };
function read(a, sounds, open = false, when = undefined) {
  const pairs = pairVowels(sounds), vowels = { want: a.vowels, said: pairs.map(p => p[1]) };
  const m = check(a.want, a.word, pairs.map(p => p[0]).join(""), { ...a, vowels });
  return { red: m.words.size, notes: notes(m.steps, a.want, a.rules, units(sounds, when), open) };
}

test("a recitation with every rule has no note, in every ayah", () => {
  for (const [key, sounds] of Object.entries(full)) assert.deepEqual(read(ayah(key), sounds), { red: 0, notes: [] }, key);
});
test("each rule that is left out is noted on its word, and no word turns red", () => {
  for (const [key, rule, w, sounds] of plain) {
    const got = read(ayah(key), sounds);
    assert.ok(got.notes.some(n => n.rule === rule && n.w === w), `${key} ${rule} ${JSON.stringify(got)}`);
    if (rule !== "izhar") assert.equal(got.red, 0, `${key} ${rule}`);        // a hidden noon there may be a missing one
  }
});
test("while reciting, no note appears that later vanishes", () => {
  for (const [key, sounds] of Object.entries(full).slice(0, 200)) {
    const a = ayah(key);
    for (let i = 5; i < sounds.length; i += 3) {
      const pairs = pairVowels(sounds.slice(0, i)), vowels = { want: a.vowels, said: pairs.map(p => p[1]) };
      const m = check(a.want, a.word, pairs.map(p => p[0]).join(""), { ...a, vowels, ends: [], open: true });
      assert.deepEqual(notes(m.steps, a.want, a.rules, units(sounds.slice(0, i)), true), [], `${key} ${sounds.slice(0, i)}`);
    }
  }
});
test("after a stop between the words, a clear noon needs no idgham", () => {
  const [key, , , sounds] = plain.find(p => p[1] === "idgham"), a = ayah(key), at = [...sounds].map((_, i) => [i, i]);
  assert.ok(read(a, sounds, false, at).notes.some(n => n.rule === "idgham"));
  const stopped = at.map(([i]) => [i * 20, i * 20]);
  assert.ok(!read(a, sounds, false, stopped).notes.some(n => n.rule === "idgham"));
});
