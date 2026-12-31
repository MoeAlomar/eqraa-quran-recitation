// node --test app/test_follow.js
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { check, forgiveStart, live, consonants, join, judge, opening, pairVowels } from "./follow.js";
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

test("the isti'adha and the basmala before the ayat are never a mistake", () => {
  const short = "ءعذبلهمنشطنرجم", long = "ءعذبلهسمععلممنشطنرجم", basmala = "بسملهرحمنرحم";
  for (const s of read("ayat.json")) for (const i of s.ayat.keys()) for (const before of [short, long, basmala, short + basmala]) {
    const a = join(s.ayat.slice(i, i + 2)), said = [...before + a.want], signs = [...Array(before.length).fill(""), ...a.vowels];
    const cut = opening(said.join(""), a.want);
    const m = forgiveStart(check(a.want, a.word, said.slice(cut).join(""), { ...a, vowels: { want: a.vowels, said: signs.slice(cut) } }));
    assert.deepEqual([m.words.size, m.added], [0, []], `${s.number}:${i + 1} ${before}`);
    for (let k = 3; k < before.length; k++) assert.ok(opening(before.slice(0, k), a.want) >= k - 3, `${s.number}:${i + 1} ${k}`);
  }
});
test("no sound of an ayah is taken for them", () => {
  for (const s of read("ayat.json")) for (const i of s.ayat.keys()) {
    const a = join(s.ayat.slice(i, i + 3));
    for (let k = 1; k <= 40; k++) assert.equal(opening(a.want.slice(0, k), a.want), 0, `${s.number}:${i + 1} ${k}`);
  }
});
test("live colours don't stop when something else is said first", () => {
  const before = "ءعذبلهمنشطنرجم";
  for (const s of read("ayat.json").slice(0, 8)) {
    const a = join(s.ayat);
    for (let k = 1; k < 30; k += 4) live(a.want, a.word, before + a.want.slice(0, k), { ...a, vowels: { want: a.vowels, said: [] } });
  }
});
test("start in the middle of the chosen ayat, then skip ahead: what comes before isn't red", () => {
  const sura = read("ayat.json")[0].ayat, a = join(sura), at = n => join(sura.slice(0, n)).want.length;
  const said = [a.want, a.vowels].map(x => [...x.slice(at(3), at(4)), ...x.slice(at(6), at(7))]);
  assert.ok(check(a.want, a.word, said[0].join(""), { ...a, vowels: { want: a.vowels, said: said[1] } }).words.size < 10);
});
