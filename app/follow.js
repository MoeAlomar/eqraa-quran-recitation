// The word rules of word_test/follow.py, in JavaScript. test_follow.js checks that both give the same marks.
export const CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي";
const VOWELS = "\u064e\u064f\u0650";          // fatha, damma, kasra
const ADDED = 3, JUMP = ADDED + 1.5;
const BEFORE_WORD = "وفبلس";          // may be joined to the front of a word. Other extra sounds go to the word before.

// The consonants of a transcript. Repeats side by side are one sound, but not with a vowel between them.
export function consonants(sounds) {
  return [...sounds].filter((c, k, all) => CONSONANTS.includes(c) && all[k - 1] !== c).join("");
}

// The same consonants, each with the vowel right after it, or "" if none was heard. Other signs are left out.
export function pairVowels(sounds) {
  const pairs = [];
  let last = "";
  for (const sign of sounds) {
    if (CONSONANTS.includes(sign) && sign !== last) pairs.push([sign, ""]);
    else if (VOWELS.includes(sign) && pairs.length) pairs.at(-1)[1] = sign;
    last = sign;
  }
  return pairs;
}

// The best way through the ayah: steps of [place in the ayah or null, what was heard or null], or "back" for a jump.
// A consonant that was heard also has its place in `said`. `ends`: places where another ayah starts, so one may stop there.
// `open`: the reciter is still speaking, so the path may end anywhere at no price. `middle`: one may start in the middle.
export function follow(want, word, said, ends = [], open = false, middle = true) {
  const n = want.length, m = said.length, w = n + 1;
  const first = [], late = new Set();
  for (let i = 0; i < n; i++) if (!i || word[i] !== word[i - 1]) {
    first.push(i);
    if (middle && word[i] >= 2 && m) late.add(i);
  }
  const s = new Float64Array((m + 1) * w), step = new Uint8Array((m + 1) * w), from = new Int32Array((m + 1) * w);
  const NONE = 0, PAIR = 1, MISSING = 2, EXTRA = 3, START = 4, BACK = 5;
  for (let j = 0; j <= m; j++) {
    const o = j * w, up = o - w;
    // Runs for every piece of sound while reciting, so it creates nothing. The first of equal ways is kept.
    for (let i = 0; i <= n; i++) {
      let best = -Infinity, how = NONE, before = 0, x;
      if (i && j && (x = s[up + i - 1] + (want[i - 1] === said[j - 1] ? 1 : -1)) > best) { best = x; how = PAIR; before = i - 1; }
      if (i && (x = s[o + i - 1] - 1) > best) { best = x; how = MISSING; before = i - 1; }
      if (j) { if ((x = s[up + i] - 1) > best) { best = x; how = EXTRA; before = i; } }
      else if (late.has(i) && -JUMP > best) { best = -JUMP; how = START; before = i; }
      if (how) { s[o + i] = best; step[o + i] = how; from[o + i] = before; }
    }
    if (!j) continue;
    let k = n;                                       // the best place later in the ayah, so far. Never one that was itself jumped to.
    for (let f = first.length - 1, at = n; f >= 0; f--) {
      const i = first[f];
      for (; at > i; at--) if (s[o + at] >= s[o + k]) k = at;
      if (s[o + k] - JUMP > s[o + i]) { s[o + i] = s[o + k] - JUMP; step[o + i] = BACK; from[o + i] = k; }
    }
    for (let i = 1; i <= n; i++)
      if (s[o + i - 1] - 1 > s[o + i]) { s[o + i] = s[o + i - 1] - 1; step[o + i] = MISSING; from[o + i] = i - 1; }
  }
  const steps = [];
  let j = m, i = n;
  if (m) for (const e of ends) if (s[m * w + e] - JUMP > s[m * w + i] - (i < n ? JUMP : 0)) i = e;
  if (open) for (let e = i = 0; e <= n; e++) if (s[m * w + e] > s[m * w + i]) i = e;
  const end = i;
  while (step[j * w + i]) {
    const h = step[j * w + i], before = from[j * w + i];
    if (h === START) return i < end ? { steps: steps.reverse(), start: i, end } : follow(want, word, said, [], open, middle && ends.length > 0);
    steps.push(h === BACK ? "back" : h === MISSING ? [i - 1, null] : h === EXTRA ? [null, said[j - 1]] : [i - 1, said[j - 1], j - 1]);
    if (h === PAIR || h === EXTRA) j--;
    i = before;
  }
  return { steps: steps.reverse(), start: 0, end };
}

// What people say before they recite, as consonants: the isti'adha (short and long) and the basmala. build.py checks the
// basmala against the sounds of the text.
const ISTIADHA = ["ءعذبلهمنشطنرجم", "ءعذبلهسمععلممنشطنرجم"], BASMALA = "بسملهرحمنرحم";

// How many of the consonants in `said` are the isti'adha or the basmala, and not the ayah. All of them while it isn't finished.
// Up to a quarter of its sounds may differ.
export function opening(said, want) {
  let at = 0;
  for (const texts of [ISTIADHA, [BASMALA]]) {
    let most = -Infinity, cut = at;
    for (const text of texts) {
      const { whole, length, part, known } = beginning(text, said.slice(at));
      if (4 * whole <= text.length) { if (text.length - 2 * whole > most) [most, cut] = [text.length - 2 * whole, at + length]; }
      // Still in the middle of it, and the ayah doesn't start like that
      else if (known >= 3 && 4 * part <= known && beginning(want, said.slice(at)).part > part) return said.length;
    }
    at = cut;
  }
  // Its last sound and the same first sound of the ayah were heard as one
  return at && at < said.length && said[at - 1] === want[0] && said[at] !== want[0] ? at - 1 : at;
}

// Differences between `text` and the start of `said`: whole: all of the text against the first `length` sounds.
// part: the first `known` sounds of the text against all of `said`.
function beginning(text, said) {
  let row = [...text.slice(0, said.length + 6)].reduce((a, _, i) => [...a, i + 1], [0]);
  const cut = row.length <= text.length;
  let whole = cut ? Infinity : text.length, length = 0;
  for (let j = 1; j <= Math.min(said.length, text.length + 6); j++) {
    const next = [j];
    for (let i = 1; i < row.length; i++) next.push(Math.min(row[i - 1] + (text[i - 1] !== said[j - 1]), row[i] + 1, next[i - 1] + 1));
    row = next;
    if (!cut && row.at(-1) < whole) [whole, length] = [row.at(-1), j];
  }
  if (said.length > text.length + 6) return { whole, length, part: Infinity, known: 0 };
  const part = Math.min(...row);
  return { whole, length, part, known: row.lastIndexOf(part) };
}

// {wrong: words marked, added: the word that each added word comes before, letters: places of wrong letters,
//  vowels: places of wrong vowels, start and end: the words from start up to end were recited}.
// A word said more than once is judged by its best reading. `also` holds a second sound that is correct at a place.
// `vowels`: {want, said}, the vowel of every consonant, or "" for none. Only two different vowels are a mistake, never
// a missing one, and never where the vowel was also said correctly in a repeat.
export function judge(want, word, said, { also = {}, ends = [], vowels = null } = {}) {
  const { steps, start, end } = follow(want, word, said, ends);
  const right = new Set(), other = new Set();
  const size = new Map(), best = new Map(), added = [];
  for (const w of word) size.set(w, (size.get(w) || 0) + 1);
  let now = new Map(), run = 0, place = start;
  const close = () => {
    for (const [w, r] of now) {
      const b = best.get(w);
      if (!b) best.set(w, { ...r });
      else {
        if (r.ok > b.ok) b.bad = r.bad;
        b.ok = Math.max(b.ok, r.ok);
        b.gone = Math.min(b.gone, r.gone);
      }
    }
    now = new Map();
  };
  for (const x of [...steps, "end"]) {
    if (Array.isArray(x) && x[0] === null) { run++; continue; }
    if (run >= ADDED) added.push(place < word.length ? word[place] : word.at(-1) + 1);
    run = 0;
    if (!Array.isArray(x)) { close(); continue; }
    const [k, c, at] = x;
    if (vowels && c === want[k] && vowels.want[k] && vowels.said[at])
      (vowels.want[k] === vowels.said[at] ? right : other).add(k);
    place = k + 1;
    if (!now.has(word[k])) now.set(word[k], { ok: 0, gone: 0, bad: [], seen: 0 });
    const r = now.get(word[k]);
    r.seen++;
    if (c === want[k]) r.ok++;
    else if (c === null || c !== also[k]) r.bad.push(k);
    if (c === null) r.gone++;
  }
  const skipped = new Set([...word.slice(0, start), ...word.slice(end)]), wrong = [], letters = [];
  for (const [w, n] of size) {
    if (skipped.has(w)) continue;
    const r = best.get(w) || { ok: 0, gone: n, bad: [] };
    // Over half doesn't match. A word with one consonant is wrong only if nothing was heard in its place.
    if (n > 1 ? 2 * (n - r.ok) > n : r.gone) wrong.push(w);
    else letters.push(...r.bad);
  }
  const sorted = list => list.sort((a, b) => a - b);
  return { wrong: sorted(wrong), added, letters: sorted(letters), start: word[start] ?? 0, end: word[end] ?? word.at(-1) + 1,
    vowels: sorted([...other].filter(k => !right.has(k) && !wrong.includes(word[k]))) };
}

// The rule of word_test/verse.py: any difference from the recited ayah makes the whole word wrong.
// {words: Map of word -> [{kind, want, heard, k}], added, start, end}. kind: word, letter, extra or vowel. k: the place in the
// ayah, or null for sounds before or after the word. `forms`: every correct way of saying each word, so tajweed isn't judged.
export function check(want, word, said, { forms, vowels, also = {}, ends = [], open = false }) {
  const { steps, start, end } = follow(want, word, said, ends, open);
  const readings = new Map(), size = new Map(), added = [], words = new Map();
  for (const w of word) size.set(w, (size.get(w) || 0) + 1);
  let now = new Map(), last = null, run = "", place = start;
  for (const x of [...steps, "end"]) {
    const jump = !Array.isArray(x);
    if (!jump && x[0] === null) { run += x[1]; continue; }
    const w = jump ? null : word[x[0]];
    if (run.length >= ADDED) { added.push(place < word.length ? word[place] : word.at(-1) + 1); run = ""; }
    if (last !== null && last !== w) now.get(last).trail = run;
    if (jump) { now = new Map(); last = null; run = ""; continue; }
    const [k, c, at] = x;
    place = k + 1;
    let r = now.get(w);
    if (!r) {
      now.set(w, r = { core: "", lead: run, trail: "", ok: 0, gone: 0, bad: [] });
      if (!readings.has(w)) readings.set(w, []);
      readings.get(w).push(r);
    } else if (run) { r.core += run; r.bad.push({ kind: "extra", want: "", heard: run, k }); }
    run = ""; last = w;
    r.core += c ?? "";
    if (c === null) r.gone++;
    if (c === want[k]) {
      r.ok++;
      const a = vowels.want[k], b = vowels.said[at];
      if (a && b && a !== b) r.bad.push({ kind: "vowel", want: a, heard: b, k });
    } else if (c === null || c !== also[k]) r.bad.push({ kind: "letter", want: want[k], heard: c ?? "", k });
  }
  const fits = (sounds, w) => !!forms[w]?.includes(sounds), of = w => readings.get(w) || [];
  // One or two extra sounds beside the word that no correct way of saying it or its neighbour explains.
  const beside = (w, { lead, trail, core }) => [
    trail && !fits(core + trail, w) && !BEFORE_WORD.includes(trail[0]) && !of(w + 1).some(x => fits(trail + x.core, w + 1)) && trail,
    lead && !fits(lead + core, w) && (BEFORE_WORD.includes(lead[0]) || !readings.has(w - 1)) &&
      !of(w - 1).some(x => fits(x.core + lead, w - 1)) && lead,
  ].filter(Boolean).map(heard => ({ kind: "extra", want: "", heard, k: null }));
  const skipped = new Set([...word.slice(0, start), ...word.slice(end)]);
  for (const [w, n] of size) {
    if (skipped.has(w)) continue;
    const all = of(w), ok = Math.max(0, ...all.map(r => r.ok));
    if (n > 1 ? 2 * (n - ok) > n : Math.min(...all.map(r => r.gone), all.length ? Infinity : 1)) {
      words.set(w, [{ kind: "word", want: "", heard: all.find(r => r.ok === ok)?.core ?? "", k: null }]);
      continue;
    }
    // A word said more than once is right if one of the readings is.
    const found = all.map(r => [...(fits(r.core, w) ? r.bad.filter(m => m.kind === "vowel") : r.bad), ...beside(w, r)]);
    if (found.every(f => f.length)) words.set(w, found.reduce((a, b) => b.length < a.length ? b : a));
  }
  return { words, added, start: word[start] ?? 0, end: word[end] ?? word.at(-1) + 1, steps, place: end };
}

// Anything before the first word may be the isti'adha or the basmala, so it isn't a mistake.
export function forgiveStart(marks) {
  marks.added = marks.added.filter(w => w !== 0);
  const first = marks.words.get(0);
  if (first?.every(m => m.kind === "extra" && m.k === null)) marks.words.delete(0);
  return marks;
}

// Colours for the words while someone is still reciting: {colours, steps}. colours: a Map of word -> true (right) or false
// (wrong). A word that isn't finished has none. `quiet`: nothing new was heard for a moment, so the last whole word is finished too.
// Right is shown as soon as the whole word was heard. Wrong waits until 3 consonants in a row match and 2 of them are in later
// words, because only then is it sure where the reciter is. A colour can still change, for example after a correction.
export function live(want, word, said, options, quiet) {
  const colours = new Map();
  if (!said) return { colours, steps: [] };
  const { words, steps, start, place } = forgiveStart(check(want, word, said, { ...options, ends: [], open: true }));
  if (!place) return { colours, steps };
  const tail = [];                                              // the words of the last consonants that match in a row
  for (let k = steps.length - 1; k >= 0 && Array.isArray(steps[k]) && steps[k][0] !== null && steps[k][1] === want[steps[k][0]]; k--)
    tail.push(word[steps[k][0]]);
  const whole = place === want.length || word[place] !== word[place - 1], last = word[place - 1];
  const { vowels } = options, open = vowels.want[place - 1] && !vowels.said[said.length - 1];     // its last vowel may still come
  for (let w = start; w <= last; w++) {
    if (w === last && !whole) break;
    if (words.has(w)) { if (quiet || (tail.length >= 3 && tail.filter(x => x > w).length >= 2)) colours.set(w, false); }
    else if (w < last || quiet || !open) colours.set(w, true);
  }
  return { colours, steps };
}

// Several ayat of one sura as one text. Words are counted through all of them.
export function join(ayat) {
  const out = { want: "", word: [], also: {}, vowels: [], ends: [], where: [], words: [], forms: [], rules: [] };
  ayat.forEach((a, n) => {
    const base = out.words.length, shift = out.want.length;
    if (n) out.ends.push(shift);
    let p = 0;
    for (const t of a.text.split(" ")) { out.words.push({ ayah: n, text: t, from: p }); p += t.length + 1; }
    out.want += a.want;
    out.word.push(...a.word.map(w => w + base));
    out.vowels.push(...a.vowels);
    out.forms.push(...a.forms);
    out.rules.push(...a.rules.map(([name, k, w]) => [name, k + shift, w + base]));
    out.where.push(...a.at.map(at => ({ ayah: n, at })));
    for (const [k, c] of Object.entries(a.also || {})) out.also[+k + shift] = c;
  });
  return out;
}
