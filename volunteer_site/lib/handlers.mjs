// What the Netlify functions do, kept apart from Netlify and Hugging Face so the tests can run it with fakes.
// The same rules as collect/server.py: only clips the page makes, one set from each device, deletion by code,
// and no internet address is ever saved.
export const CODE = /^[A-HJ-NP-Z2-9]{8}$/;
export const FIELDS = new Set(["code", "device", "name", "group", "date", "consent_text_version", "language", "agreed", "microphone",
  "microphone_other", "microphone_settings", "sex", "age", "tajweed", "riwayah"]);
export const MOST = 30;                     // ayat from one person, the same as on the page
export const MAX_BODY = 5_500_000;          // Netlify refuses bodies over 6 MB
export const MAX_CLIP = 2_500_000;          // 60 seconds of FLAC is at most about 1.9 MB
const SAMPLES = [0.3 * 16000, 60 * 16000];  // shortest and longest clip

export class Refused extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export function checkConsent(c, plan) {
  if (!c || typeof c !== "object" || Array.isArray(c) || !Object.keys(c).every(k => FIELDS.has(k)) || !CODE.test(String(c.code)))
    throw new Refused(422, "consent.json is not from the page");
  if (c.consent_text_version !== plan.version || !["train", "test"].includes(c.group))
    throw new Refused(422, "The page is out of date. Open the link again.");
  if (typeof (c.microphone_other ?? "") !== "string" || (c.microphone_other ?? "").length > 60)
    throw new Refused(422, "The microphone's name is too long");
  if (!CODE.test(String(c.device)) || typeof c.name !== "string" || c.name.trim().length < 1 || c.name.trim().length > 40)
    throw new Refused(422, "The name or nickname is missing or too long");
  for (const q of ["age", "tajweed"])
    if (q in c && !plan.choices[q].includes(c[q])) throw new Refused(422, `This answer is not on the page: ${q}`);
  if (c.riwayah !== "hafs") throw new Refused(422, "Only Hafs is recorded for now");
  if (c.agreed !== true) throw new Refused(422, "Nobody agreed to the policy");
  if (JSON.stringify(c).length > 10_000) throw new Refused(422, "consent.json is not from the page");
}

// Only the exact kind of FLAC file the page makes: 16,000 samples a second, 1 channel, 16 bits, 0.3 to 60 seconds.
export function checkFlac(b, name) {
  const bad = what => new Refused(422, `${name} ${what}`);
  if (b.length < 42 || b.length > MAX_CLIP || String.fromCharCode(...b.subarray(0, 4)) !== "fLaC") throw bad("is not a FLAC file from the page");
  if ((b[4] & 127) !== 0 || (b[5] << 16 | b[6] << 8 | b[7]) !== 34) throw bad("is not a FLAC file from the page");
  const rate = b[18] << 12 | b[19] << 4 | b[20] >> 4, channels = (b[20] >> 1 & 7) + 1, depth = ((b[20] & 1) << 4 | b[21] >> 4) + 1;
  const samples = (b[21] & 15) * 2 ** 32 + (b[22] << 24 >>> 0) + (b[23] << 16) + (b[24] << 8) + b[25];
  if (rate !== 16000 || channels !== 1 || depth !== 16) throw bad("has the wrong format");
  if (samples < SAMPLES[0] || samples > SAMPLES[1]) throw bad("has the wrong length");
}

export function checkClips(clips, consent, plan) {
  if (clips.length < 1 || clips.length > MOST) throw new Refused(422, "The upload holds no clips, or too many");
  const allowed = new Set(consent.group === "train" ? plan.train : [...plan.train, ...plan.test]), names = new Set();
  for (const {name, bytes} of clips) {
    const m = /^(\w{3,6})_(normal|fast)\.flac$/.exec(name);
    if (!m || !allowed.has(m[1]) || names.has(name)) throw new Refused(422, "The upload holds a file we didn't ask for");
    names.add(name);
    checkFlac(bytes, name);
  }
}

const hour = () => new Date().toISOString().slice(0, 13);

// store: get(key) -> parsed JSON or null, set(key, value), delete(key). hub: upload(files, title), remove(code, title).
export function makeHandlers({store, hub, plan, perHour = 300}) {
  // One count for the whole site, not for each address: addresses are never saved.
  async function limit(what) {
    const key = `hour/${what}/${hour()}`, n = (await store.get(key)) || 0;
    if (n >= perHour) throw new Refused(429, "Too many requests. Try again in an hour.");
    await store.set(key, n + 1);
  }

  async function upload(form) {
    let consent;
    try { consent = JSON.parse(form.consent); } catch { throw new Refused(422, "consent.json is not from the page"); }
    checkConsent(consent, plan);
    checkClips(form.clips, consent, plan);
    const {code, device} = consent;
    if (await store.get(`deleted/${code}`)) throw new Refused(410, "This recording was deleted.");
    const person = await store.get(`person/${code}`), owner = await store.get(`device/${device}`);
    // One set from each device. The same set may come in several parts, or again when a phone missed our answer.
    if ((owner && owner !== code) || (person && person.device !== device))
      throw new Refused(409, "We already have recordings from this device.");
    const had = new Set(person?.clips || []), now = new Set([...had, ...form.clips.map(c => c.name)]);
    if (now.size > MOST) throw new Refused(422, "The upload holds no clips, or too many");
    await limit("upload");

    await hub.upload([
      {path: `recordings/${code}/consent.json`, bytes: new TextEncoder().encode(JSON.stringify(consent, null, 1) + "\n")},
      ...form.clips.map(c => ({path: `recordings/${code}/${c.name}`, bytes: c.bytes})),
    ], `Recordings ${code}`);

    await store.set(`device/${device}`, code);
    await store.set(`person/${code}`, {device, group: consent.group, clips: [...now]});
    if (consent.group === "train") {       // how many training voices read each ayah, so the page can pick the ones with fewest
      const ayat = new Set([...now].map(n => n.split("_")[0])), before = new Set([...had].map(n => n.split("_")[0]));
      const fresh = [...ayat].filter(a => !before.has(a));
      if (fresh.length) {
        const counts = (await store.get("counts")) || {};
        for (const a of fresh) counts[a] = (counts[a] || 0) + 1;
        await store.set("counts", counts);
      }
    }
    return {received: true, clips: now.size};
  }

  async function remove(code) {
    await limit("delete");
    const person = CODE.test(code) ? await store.get(`person/${code}`) : null;
    if (!person) throw new Refused(404, "We have no recording with this code.");
    await hub.remove(code, `Delete ${code}`);
    await store.delete(`device/${person.device}`);        // we forget the device too, so it may send again
    await store.delete(`person/${code}`);
    await store.set(`deleted/${code}`, true);
    if (person.group === "train") {
      const counts = (await store.get("counts")) || {};
      for (const a of new Set(person.clips.map(n => n.split("_")[0]))) if (counts[a] > 0) counts[a] -= 1;
      await store.set("counts", counts);
    }
  }

  return {upload, remove, counts: async () => (await store.get("counts")) || {}};
}
