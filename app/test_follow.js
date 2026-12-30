// node --test app/test_follow.js
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { check, live, consonants, hearBounces, missedBounces, join, judge, pairVowels } from "./follow.js";
const read = name => JSON.parse(readFileSync(new URL(name, import.meta.url)));
const word = [0, 0, 0, 1, 1, 1, 1, 2, 2], want = "بتثجحخدرز";      // made-up sounds, not Quran text

test("the same marks as word_test/follow.py", () => {
  for (const [want, word, said, wrong, added, ends = [], end = word.at(-1) + 1] of read("cases.json")) {
    const m = judge(want, word, said, { ends });
    assert.deepEqual([m.wrong, m.added, m.end], [wrong, added, end], said);
  }
});
test("a wrong letter, a correction, and a second correct sound", () => {
  assert.deepEqual(judge(want, word, "بتثجحفدرز").letters, [5]);
  assert.deepEqual(judge(want, word, "بتثجحفدجحخدرز").letters, []);
  assert.deepEqual(judge(want, word, "بتثجحفدرز", { also: { 5: "ف" } }).letters, []);
  assert.deepEqual(judge(want, word, "بتثفقكهرز").letters, []);        // the whole word is marked instead
});
test("only consonants, and side-by-side repeats once", () => assert.equal(consonants("ببَتتُۥۥتن"), "بتتن"));
test("a perfect recitation of every ayah and of every whole sura has no mark", () => {
  for (const s of read("ayat.json")) for (const ayat of [...s.ayat.map(a => [a]), s.ayat]) {
    const a = join(ayat);
    if (a.want.length > 600) continue;                                 // to keep the test short
    const vowels = { want: a.vowels, said: a.vowels };
    const m = judge(a.want, a.word, a.want, { ...a, vowels });
    assert.deepEqual([m.wrong, m.added, m.letters, m.vowels, m.start, m.end], [[], [], [], [], 0, a.words.length], s.name);
    for (const e of a.ends) {                                          // stops after any ayah
      const m = judge(a.want, a.word, a.want.slice(0, e), { ...a, vowels });
      assert.deepEqual([m.wrong, m.added, m.letters, m.vowels, m.start], [[], [], [], [], 0], s.name);
      if (a.want.length - e > 4) assert.equal(m.end, a.word[e], s.name);
    }
    assert.equal(a.words.length, a.word.at(-1) + 1);
  }
});
test("each consonant points at a letter of its own word", () => {
  for (const s of read("ayat.json")) for (const a of s.ayat)
    a.at.forEach((at, k) => assert.equal(a.text.slice(0, at).split(" ").length - 1, a.word[k]));
});
test("each consonant with its vowel, as word_test/vowels.py does it", () => {
  assert.deepEqual(pairVowels("بَاا يلُ"), [["ب", "َ"], ["ي", ""], ["ل", "ُ"]]);
  assert.deepEqual(pairVowels("بَللَلَ"), [["ب", "َ"], ["ل", "َ"], ["ل", "َ"]]);
});
test("a wrong vowel is marked, but not a missing one or one that was corrected", () => {
  const right = "بَتُثِ", check = said => {
    const a = pairVowels(right), b = pairVowels(said), list = (p, k) => p.map(x => x[k]);
    return judge(list(a, 0).join(""), [0, 0, 0], list(b, 0).join(""), { vowels: { want: list(a, 1), said: list(b, 1) } }).vowels;
  };
  assert.deepEqual(check(right), []);
  assert.deepEqual(check("بَتَثِ"), [1]);
  assert.deepEqual(check("بَتثِ"), []);
  assert.deepEqual(check("بَتَثِبَتُثِ"), []);
});
test("any mistake marks the word, the same as word_test/verse.py", () => {
  for (const c of read("verse_cases.json")) {
    const m = check(c.want, c.word, c.said, { forms: c.forms, vowels: { want: c.vowels, said: c.heard } });
    const marks = Object.fromEntries([...m.words].map(([w, f]) => [w, f.map(x => [x.kind, x.want, x.heard])]));
    assert.deepEqual([marks, m.added], [c.marks, c.added], c.said);
  }
});
test("no mark on a perfect recitation of every ayah and whole suras", () => {
  for (const s of read("ayat.json")) for (const ayat of [...s.ayat.map(a => [a]), s.ayat]) {
    const a = join(ayat);
    if (a.want.length > 600) continue;
    const m = check(a.want, a.word, a.want, { ...a, vowels: { want: a.vowels, said: a.vowels } });
    assert.deepEqual([[...m.words], m.added, m.start, m.end], [[], [], 0, a.words.length], s.name);
  }
});
test("colours while reciting: every correct word turns green once and stays green", () => {
  for (const s of read("ayat.json").slice(20)) for (const ayah of s.ayat) {
    const a = join([ayah]), done = new Set();
    for (let k = 1; k <= a.want.length; k++) {
      const vowels = { want: a.vowels, said: a.vowels.slice(0, k) };
      const now = live(a.want, a.word, a.want.slice(0, k), { ...a, vowels }, k === a.want.length).colours;
      for (const [w, ok] of now) { assert.ok(ok, `${s.name} ${ayah.text}, word ${w}, after ${k}`); done.add(w); }
      for (const w of done) assert.ok(now.has(w));
    }
    assert.equal(done.size, a.words.length);
  }
});
test("colours while reciting: a wrong word waits for the next words, or for a pause", () => {
  const forms = [["بتث"], ["جحخ"], ["درز"]], w = [0, 0, 0, 1, 1, 1, 2, 2, 2], none = { want: Array(9).fill(""), said: [] };
  const now = (said, quiet = false) => [...live("بتثجحخدرز", w, said, { forms, vowels: none }, quiet).colours];
  assert.deepEqual(now("بت"), []);
  assert.deepEqual(now("بتث"), [[0, true]]);
  assert.deepEqual(now("بتثجفخ"), [[0, true]]);
  assert.deepEqual(now("بتثجفخ", true), [[0, true], [1, false]]);
  assert.deepEqual(now("بتثجفخدر"), [[0, true], [1, false]]);
  assert.deepEqual(now("بتثدرز"), [[0, true], [1, false], [2, true]]);                       // forgotten
  assert.deepEqual(now("بتثجفخدربتثجحخ"), [[0, true], [1, true]].concat(now("بتثجفخدربتثجحخ").slice(2)));   // corrected
});
test("a qalqalah that wasn't heard is a note, unless the reciter went on or repeated it", () => {
  const Q = "\u0687", w = [0, 0, 0, 1, 1, 1], forms = [["بتث"], ["جحد"]];
  const notes = (sounds, open) => {
    const pairs = pairVowels(sounds), vowels = { want: Array(6).fill(""), said: pairs.map(p => p[1]) }, bounce = { want: [5], said: hearBounces(sounds) };
    const m = check("بتثجحد", w, pairs.map(p => p[0]).join(""), { forms, vowels });
    assert.equal(m.words.size, sounds.includes("ط") ? 1 : 0);
    return missedBounces(m.steps, { vowels, bounce }, open);
  };
  assert.deepEqual(hearBounces("بَد" + Q + "ددَ"), [false, true, false]);
  assert.deepEqual(notes("بتثجحد" + Q), []);
  assert.deepEqual(notes("بتثجحد"), [5]);
  assert.deepEqual(notes("بتثجحدد"), [5]);
  assert.deepEqual(notes("بتثجحد", true), []);
  assert.deepEqual(notes("بتثجحدُ"), []);
  assert.deepEqual(notes("بتثجحط"), [5]);
  assert.deepEqual(notes("بتثجحدبتثجحد" + Q), []);
});
test("the places of qalqalah hold only its five letters", () => {
  const ayat = read("ayat.json").flatMap(s => s.ayat);
  assert.ok(ayat.every(a => a.bounce.every(k => "قطبجد".includes(a.want[k]))));
  assert.ok(ayat.some(a => a.bounce.length));
});
