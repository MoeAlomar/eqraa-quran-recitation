// The word rules of word_test/follow.py, in JavaScript. test_follow.js checks that both give the same marks.
export const CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي";
const ADDED = 3, JUMP = ADDED + 1.5;

// The consonants of a transcript. Repeats side by side are one sound, but not with a vowel between them.
export function consonants(sounds) {
  return [...sounds].filter((c, k, all) => CONSONANTS.includes(c) && all[k - 1] !== c).join("");
}

// The best way through the ayah: steps of [place in the ayah or null, what was heard or null], or "back" for a jump.
export function follow(want, word, said) {
  const n = want.length, m = said.length, w = n + 1;
  const first = [], late = new Set();
  for (let i = 0; i < n; i++) if (!i || word[i] !== word[i - 1]) {
    first.push(i);
    if (word[i] >= 2 && m) late.add(i);
  }
  const s = new Float64Array((m + 1) * w), step = new Uint8Array((m + 1) * w), from = new Int32Array((m + 1) * w);
  const NONE = 0, PAIR = 1, MISSING = 2, EXTRA = 3, START = 4, BACK = 5;
  for (let j = 0; j <= m; j++) {
    const o = j * w, up = o - w;
    for (let i = 0; i <= n; i++) {
      let best = -Infinity, how = NONE, before = 0;
      const way = (x, h, b) => { if (x > best) [best, how, before] = [x, h, b]; };
      if (i && j) way(s[up + i - 1] + (want[i - 1] === said[j - 1] ? 1 : -1), PAIR, i - 1);
      if (i) way(s[o + i - 1] - 1, MISSING, i - 1);
      if (j) way(s[up + i] - 1, EXTRA, i);
      else if (late.has(i)) way(-JUMP, START, i);
      if (how) { s[o + i] = best; step[o + i] = how; from[o + i] = before; }
    }
    if (!j) continue;
    const row = s.slice(o, o + w);
    let k = n;                                       // the best place later in the ayah, so far
    for (let f = first.length - 1, at = n; f >= 0; f--) {
      const i = first[f];
      for (; at > i; at--) if (row[at] >= row[k]) k = at;
      if (row[k] - JUMP > s[o + i]) { s[o + i] = row[k] - JUMP; step[o + i] = BACK; from[o + i] = k; }
    }
    for (let i = 1; i <= n; i++)
      if (s[o + i - 1] - 1 > s[o + i]) { s[o + i] = s[o + i - 1] - 1; step[o + i] = MISSING; from[o + i] = i - 1; }
  }
  const steps = [];
  let j = m, i = n;
  while (step[j * w + i]) {
    const h = step[j * w + i], before = from[j * w + i];
    if (h === START) return { steps: steps.reverse(), start: i };
    steps.push(h === BACK ? "back" : h === MISSING ? [i - 1, null] : h === EXTRA ? [null, said[j - 1]] : [i - 1, said[j - 1]]);
    if (h === PAIR || h === EXTRA) j--;
    i = before;
  }
  return { steps: steps.reverse(), start: 0 };
}

// {wrong: words marked, added: the word that each added word comes before, letters: places of wrong letters}.
// A word said more than once is judged by its best reading. `also` holds a second sound that is correct at a place.
export function judge(want, word, said, also = {}) {
  const { steps, start } = follow(want, word, said);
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
    const [k, c] = x;
    place = k + 1;
    if (!now.has(word[k])) now.set(word[k], { ok: 0, gone: 0, bad: [], seen: 0 });
    const r = now.get(word[k]);
    r.seen++;
    if (c === want[k]) r.ok++;
    else if (c === null || c !== also[k]) r.bad.push(k);
    if (c === null) r.gone++;
  }
  const skipped = new Set(word.slice(0, start)), wrong = [], letters = [];
  for (const [w, n] of size) {
    if (skipped.has(w)) continue;
    const r = best.get(w) || { ok: 0, gone: n, bad: [] };
    // Over half doesn't match. A word with one consonant is wrong only if nothing was heard in its place.
    if (n > 1 ? 2 * (n - r.ok) > n : r.gone) wrong.push(w);
    else letters.push(...r.bad);
  }
  return { wrong: wrong.sort((a, b) => a - b), added, letters: letters.sort((a, b) => a - b), start: word[start] ?? 0 };
}

// Several ayat of one sura as one text. Words are counted through all of them.
export function join(ayat) {
  const out = { want: "", word: [], also: {}, where: [], words: [] };
  ayat.forEach((a, n) => {
    const base = out.words.length, shift = out.want.length;
    let p = 0;
    for (const t of a.text.split(" ")) { out.words.push({ ayah: n, text: t, from: p }); p += t.length + 1; }
    out.want += a.want;
    out.word.push(...a.word.map(w => w + base));
    out.where.push(...a.at.map(at => ({ ayah: n, at })));
    for (const [k, c] of Object.entries(a.also || {})) out.also[+k + shift] = c;
  });
  return out;
}
