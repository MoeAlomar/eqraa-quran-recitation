// Where in the text is the reciter? An experiment: not used by the app yet. The next step after it is live() in follow.js,
// on the ayat around the place. Everything here works on consonants, like follow.js.
const SHORTEST = 6, WINDOW = 14, AHEAD = 2;      // consonants needed before a guess; consonants compared; edits the best place must be ahead

// The fewest edits (another, missing or extra consonant) that turn a piece of `text` ending at each place into `heard`.
export function edits(text, heard) {
  let row = new Uint8Array(text.length + 1);                         // the piece may begin anywhere, so starting costs nothing
  for (let j = 1; j <= heard.length; j++) {
    const now = new Uint8Array(text.length + 1);
    now[0] = j;
    for (let i = 1; i <= text.length; i++)
      now[i] = Math.min(row[i - 1] + (text[i - 1] === heard[j - 1] ? 0 : 1), row[i] + 1, now[i - 1] + 1);
    row = now;
  }
  return row;
}

// The place just after the last consonant heard, or null when it isn't sure yet: too little heard, too many differences,
// or another place fits almost as well (a repeated phrase). Then the app waits for more sound and doesn't guess.
export function find(text, said) {
  const heard = said.slice(-WINDOW);
  if (heard.length < SHORTEST) return null;
  const cost = edits(text, heard);
  let best = 0;
  for (let i = 1; i < cost.length; i++) if (cost[i] < cost[best]) best = i;
  if (cost[best] > heard.length / 4) return null;
  for (let i = 0; i < cost.length; i++) if (Math.abs(i - best) > 3 && cost[i] < cost[best] + AHEAD) return null;
  return best;
}

// Follow someone who starts anywhere on the page and may jump. `page`: from join() in follow.js. hear(pairs) takes every consonant
// heard so far with its vowel, and returns {place, colours, jumps}: place is null while it is still searching.
// First find() looks at the whole page. Then live() colours the words from there on. find() goes on searching, so a jump is noticed.
const FAR = 20, KEPT = 8;                        // consonants away that count as a jump; consonants kept from before it was noticed
export function tracker(page, live) {
  const { want, word } = page, first = [];       // first[w]: the first consonant of word w
  word.forEach((w, k) => { first[w] ??= k; });
  let from = null, since = 0, place = null, checked = 0;     // the word and the heard consonant where this part began
  const colours = new Map(), jumps = [];
  const start = (k, n) => {                      // begin at the first whole word from consonant k on, or one consonant before it; n was heard there
    const next = first.findIndex(f => f >= k), w = first[next] !== k && next && first[next - 1] === k - 1 ? next - 1 : next;
    if (w < 0) return false;
    [from, since] = [w, n + Math.max(0, first[w] - k)];
    return true;
  };
  return {
    hear(pairs, quiet = false) {
      const said = pairs.map(p => p[0]).join("");
      for (checked = Math.max(checked, 0); checked < said.length; checked++) {
        const n = checked + 1, at = find(want, said.slice(since, n));
        if (from === null) {
          if (at !== null && start(at - n, 0)) place = at;
        } else if (at !== null && Math.abs(at - place) > FAR && n - since >= KEPT) {
          const old = place;
          if (start(at - KEPT, n - KEPT)) { jumps.push([word[Math.min(old, word.length - 1)], from]); place = at; }
        } else if (at !== null) place = at;
      }
      if (from === null) return { place: null, colours, jumps };
      const cut = first[from], shift = w => w - from, heard = pairs.slice(since);
      const found = live(want.slice(cut), word.slice(cut).map(shift), heard.map(p => p[0]).join(""), {
        forms: page.forms.slice(from), vowels: { want: page.vowels.slice(cut), said: heard.map(p => p[1]) },
        also: Object.fromEntries(Object.entries(page.also).map(([k, c]) => [k - cut, c])) }, quiet);
      for (const [w, c] of found.colours) colours.set(w + from, c);
      const last = found.steps.findLast(x => Array.isArray(x) && x[0] !== null && x[1] !== null);
      if (last) place = cut + last[0] + 1;
      return { place, colours, jumps };
    },
  };
}
