// Notes about tajweed, from the signs that the model writes. A note is never a mistake: the colours don't use this file.
// tajweed.py lists the rules of every ayah. The model learned from correct recitation only. How often it notices a rule that was
// left out has not been measured with labels.
import { CONSONANTS } from "./follow.js";
const VOWELS = "\u064e\u064f\u0650", LONG = "\u0627\u06e5\u06e6", NOON = "\u06ba", MEEM = "\u06fe", BOUNCE = "\u0687", SAKT = "\u06dc";
const PAUSE = 15;              // rows of 40 ms between two sounds. After a stop, the two words don't touch, so no rule joins them.

// One entry for each heard consonant, with the signs around it. `when`: the first and last row of every sign, if known.
// noon, meem: how much of a hidden noon or meem came before it. gap: the longest silence since the consonant before it.
export function units(sounds, when) {
  const out = [];
  let last = "", noon = 0, meem = 0, gap = 0;
  [...sounds].forEach((c, i) => {
    const u = out.at(-1);
    if (when && i) gap = Math.max(gap, when[i][0] - when[i - 1][1]);
    if (CONSONANTS.includes(c)) {
      if (c === last) u.run++;
      else { out.push({ c, run: 1, vowel: "", long: 0, bounce: false, sakt: false, noon, meem, gap }); noon = meem = gap = 0; }
    } else if (c === NOON) noon++;
    else if (c === MEEM) meem++;
    else if (u) {
      if (VOWELS.includes(c)) u.vowel = c;
      else if (LONG.includes(c)) u.long++;
      else if (c === BOUNCE) u.bounce = true;
      else if (c === SAKT) u.sakt = true;
    }
    last = c;
  });
  return out;
}

// Each rule answers "" when it was heard, or says what is missing. u: the heard consonant, extra: other consonants heard just
// before it, next and later: the two heard after it. The limits lie halfway: a normal double letter is written twice, and one
// with ghunnah 4 times; a short madd has 2 counts, a long one 4 or 6. A short ghunnah on ي and و isn't noted: the model often
// writes it short even for al-Qahtani.
const nasal = (sign, clear) => ({ u, extra }) => u[sign] ? "" : extra.includes(clear) ? "clear" : "gone";
const RULES = {
  qalqalah: ({ u }) => u.bounce || u.vowel ? "" : "gone",       // a vowel: the reciter went on, so none is needed
  sakt: ({ u, next }) => u.sakt || next?.gap >= 5 ? "" : "gone",
  ikhfa: nasal("noon", "ن"),
  iqlab: nasal("meem", "ن"),
  ikhfa_meem: nasal("meem", "م"),
  idgham: ({ u, extra }) => extra.includes("ن") ? "clear" : "نم".includes(u.c) && u.run < 3 ? "short" : "",
  idgham_plain: ({ extra }) => extra.includes("ن") ? "clear" : "",
  ghunnah: ({ u }) => u.run < 3 ? "short" : "",
  izhar: ({ u }) => u.noon ? "hidden" : "",
  madd_lazim: ({ u }) => u.long < 4 ? "short" : "",
  madd_muttasil: ({ u }) => u.long < 3 ? "short" : "",
  madd: ({ u }) => u.long < 2 && u.vowel ? "short" : "",         // a longer one is never noted: it may stand before a stop
};
const JOINS = ["ikhfa", "iqlab", "ikhfa_meem", "idgham", "idgham_plain", "izhar"];

// {rule, why, k, w}: the places where a rule wasn't heard. steps: from follow.js. rules: [name, k, w], from ayat.json.
// One good reading of a repeated word is enough. `open`: more sound may still come, so the last sounds are left out.
export function notes(steps, want, rules, heard, open = false) {
  const at = new Map(), good = new Set(), missed = new Map();
  for (const [name, k, w] of rules) at.set(k, [...(at.get(k) || []), [name, w]]);
  let extra = "";
  for (const x of steps) {
    if (!Array.isArray(x)) { extra = ""; continue; }
    const [k, c, j] = x;
    if (k === null) { extra += c; continue; }
    const u = heard[j];
    for (const [rule, w] of (u && at.get(k)) || []) {
      if (c !== want[k] && rule !== "qalqalah") continue;
      // In "nin" the added noon can be the one that was matched, and the word's own noon the extra one.
      const a = heard[j - 1], twice = !extra && a && !a.vowel && heard[j - 2]?.c === a.c ? a.c : "";
      // A stop may lie before an extra noon or after it.
      const stop = JOINS.includes(rule) && heard.slice(j - extra.length, j + 1).some(x => x.gap >= PAUSE);
      const soon = open && j >= heard.length - 1;
      const why = stop || soon ? "" : RULES[rule]({ u, extra: extra + twice, next: heard[j + 1] });
      if (why) missed.set(`${rule} ${k}`, { rule, why, k, w }); else good.add(`${rule} ${k}`);
    }
    extra = "";
  }
  return [...missed].filter(([id]) => !good.has(id)).map(([, note]) => note).sort((a, b) => a.k - b.k);
}
