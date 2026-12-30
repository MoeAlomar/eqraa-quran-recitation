// The planned test of Eqraa against Manar, and how it is counted. manar.html is the page.
// words: which words carry the planned mistake, counted from 0, or from the end when negative.
// No Quran text here. The page takes it from ayat.json.
const row = (sura, aya, type = "correct", words = [], todo = "Recite it normally", from = null) => ({ sura, aya, type, words, todo, from });
export const PLAN = [
  row(97, 1),
  row(101, 5, "letter", [-1], "In the marked word, say س instead of ش"),
  row(88, 20, "vowel", [-1], "In the marked word, say fatha instead of damma on س"),
  row(108, 1),
  row(107, 3, "word", [3], "Leave out the marked word"),
  row(99, 8, "tajweed", [0, 1], "Between the marked words, say a clear ن with no idgham"),
  row(100, 1, "letter", [-1], "In the marked word, say ه instead of ح"),
  row(106, 3),
  row(105, 5, "vowel", [0], "In the marked word, say kasra instead of fatha on ع"),
  row(88, 19, "word", [2], "Leave out the marked word"),
  row(109, 1),
  row(112, 1, "tajweed", [-1], "Stop on the marked word with no qalqalah"),
  row(99, 6, "letter", [1], "In the marked word, say س instead of ص"),
  row(82, 4, "vowel", [-1], "In the marked word, say fatha instead of damma on ب"),
  row(111, 1),
  row(81, 2, "word", [-1], "Instead of the marked word, say", [82, 2]),
  row(90, 18, "tajweed", [0], "In the marked word, make the madd only 2 counts"),
  row(102, 2, "letter", [-1], "In the marked word, say ك instead of ق"),
  row(114, 2),
  row(101, 6, "vowel", [2], "In the marked word, say fatha instead of damma on ق"),
  row(88, 18, "word", [-1], "Instead of the marked word, say", [88, 19]),
  row(104, 1),
  row(113, 2, "tajweed", [0, 1], "Between the marked words, say a clear ن with no ikhfa"),
  row(96, 1),
];
export const planned = (item, count) => item.words.map(w => w < 0 ? count + w : w);

// One app on one ayah. red: words marked wrong. notes: words with a tajweed note. added: places where an extra word was marked.
// A dotted tajweed note counts only for a planned tajweed mistake. It is never a false alarm.
export function score(item, count, { red, notes = [], added = [] }) {
  const target = planned(item, count), hit = w => target.includes(w);
  return { caught: red.some(hit) || item.type === "tajweed" && notes.some(hit),
    false: red.filter(w => !hit(w)).length + added.filter(n => !hit(n) && !hit(n - 1)).length };
}

// results[n] = { count, eqraa, manar } or nothing. manar is null when Manar gave no answer: then neither app is counted there.
export function totals(results) {
  const kinds = ["letter", "vowel", "word", "tajweed"], sum = { right: 0, done: 0, noAnswer: 0 };
  for (const app of ["eqraa", "manar"]) sum[app] = { false: 0, mistakes: 0, ...Object.fromEntries(kinds.map(k => [k, 0])) };
  for (const k of kinds) sum[k] = 0;
  results.forEach((r, n) => {
    if (!r) return;
    if (!r.manar) { sum.noAnswer++; return; }
    const { type, words } = PLAN[n];
    sum.done++;
    sum.right += r.count - words.length;
    if (type !== "correct") sum[type]++;
    for (const app of ["eqraa", "manar"]) {
      const s = score(PLAN[n], r.count, r[app]);
      sum[app].false += s.false;
      if (type !== "correct" && s.caught) sum[app][type]++;
    }
  });
  sum.mistakes = sum.letter + sum.vowel + sum.word;
  for (const app of ["eqraa", "manar"]) sum[app].mistakes = sum[app].letter + sum[app].vowel + sum[app].word;
  return sum;
}
