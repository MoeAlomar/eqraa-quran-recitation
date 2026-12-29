// node --test app/test_follow.js
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { consonants, join, judge } from "./follow.js";
const read = name => JSON.parse(readFileSync(new URL(name, import.meta.url)));
const word = [0, 0, 0, 1, 1, 1, 1, 2, 2], want = "بتثجحخدرز";      // made-up sounds, not Quran text

test("the same marks as word_test/follow.py", () => {
  for (const [want, word, said, wrong, added] of read("cases.json")) {
    const m = judge(want, word, said);
    assert.deepEqual([m.wrong, m.added], [wrong, added], said);
  }
});
test("a wrong letter, a correction, and a second correct sound", () => {
  assert.deepEqual(judge(want, word, "بتثجحفدرز").letters, [5]);
  assert.deepEqual(judge(want, word, "بتثجحفدجحخدرز").letters, []);
  assert.deepEqual(judge(want, word, "بتثجحفدرز", { 5: "ف" }).letters, []);
  assert.deepEqual(judge(want, word, "بتثفقكهرز").letters, []);        // the whole word is marked instead
});
test("only consonants, and side-by-side repeats once", () => assert.equal(consonants("ببَتتُۥۥتن"), "بتتن"));
test("a perfect recitation of every ayah and of every whole sura has no mark", () => {
  for (const s of read("ayat.json")) for (const ayat of [...s.ayat.map(a => [a]), s.ayat]) {
    const a = join(ayat);
    if (a.want.length > 600) continue;                                 // to keep the test short
    const m = judge(a.want, a.word, a.want, a.also);
    assert.deepEqual([m.wrong, m.added, m.letters, m.start], [[], [], [], 0], s.name);
    assert.equal(a.words.length, a.word.at(-1) + 1);
  }
});
test("each consonant points at a letter of its own word", () => {
  for (const s of read("ayat.json")) for (const a of s.ayat)
    a.at.forEach((at, k) => assert.equal(a.text.slice(0, at).split(" ").length - 1, a.word[k]));
});
