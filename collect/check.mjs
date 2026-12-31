// Accepts only what the volunteers' page makes. Every upload is a small zip: consent.json, then WAV files.
import text from "../fast_test/volunteer_text.json" with { type: "json" };
import plan from "../fast_test/volunteer_ayat.json" with { type: "json" };

export const CODE = /^[A-HJ-NP-Z2-9]{8}$/;
export const MOST = 30;                          // ayat from one person, the same as on the page
const SECONDS = [0.3, 60];                       // shortest and longest clip
const FIELDS = new Set(["code", "device", "name", "group", "date", "consent_text_version", "language", "agreed", "microphone", "microphone_other",
  "microphone_settings", "sex", "age", "tajweed", "riwayah"]);
const train = plan.train.map(ayah => ayah.map(n => String(n).padStart(3, "0")).join(""));
const AYAT = { train: new Set(train), test: new Set([...train, ...plan.test]) };       // what each kind of voice may read

const need = (ok, why) => { if (!ok) throw Object.assign(new Error(why), { refused: true }); };

// Read the zip without unpacking anything to disk. Only files that are stored as they are: compressed ones can grow huge.
function unzip(bytes) {
  const b = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.length), files = [];
  let p = 0;
  while (p + 30 <= b.length && b.readUInt32LE(p) === 0x04034b50) {
    const size = b.readUInt32LE(p + 18), name = b.readUInt16LE(p + 26), extra = b.readUInt16LE(p + 28), at = p + 30 + name + extra;
    need(b.readUInt16LE(p + 8) === 0 && size === b.readUInt32LE(p + 22), "Compressed files are not accepted");
    need(at + size <= b.length, "The zip is cut off");
    files.push([b.toString("utf8", p + 30, p + 30 + name), b.subarray(at, at + size)]);
    p = at + size;
  }
  need(files.length > 1 && p + 4 <= b.length && b.readUInt32LE(p) === 0x02014b50 && b.readUInt32LE(b.length - 22) === 0x06054b50, "The zip can't be read");
  return files;
}

// Only the exact kind of WAV file the page makes: 16,000 samples a second, 1 channel, 16 bits.
function checkClip(name, b) {
  need(b.length >= 44 && b.toString("latin1", 0, 4) === "RIFF" && b.toString("latin1", 8, 16) === "WAVEfmt " && b.toString("latin1", 36, 40) === "data",
    `${name} is not a WAV file from the page`);
  const format = [b.readUInt16LE(20), b.readUInt16LE(22), b.readUInt32LE(24), b.readUInt32LE(28), b.readUInt16LE(32), b.readUInt16LE(34)];
  need(format.join() === "1,1,16000,32000,2,16" && b.readUInt32LE(40) === b.length - 44, `${name} has the wrong format`);
  const seconds = (b.length - 44) / 32000;
  need(seconds >= SECONDS[0] && seconds <= SECONDS[1], `${name} has the wrong length`);
}

function checkConsent(c) {
  need(c && typeof c === "object" && Object.keys(c).every(k => FIELDS.has(k)) && CODE.test(c.code), "consent.json is not from the page");
  need(c.consent_text_version === text.version && Object.hasOwn(AYAT, c.group), "The page is out of date. Open the link again.");
  need(CODE.test(c.device) && typeof c.name === "string" && c.name.trim() && c.name.trim().length <= 40, "The name or nickname is missing or too long");
  const other = c.microphone_other ?? "";
  need(typeof other === "string" && other.length <= 60 && (c.microphone !== "other" || other.trim()), "The microphone's name is missing or too long");
  need(Number.isInteger(c.age) && c.age >= 18 && c.age <= 99, "The age must be a number from 18 to 99");     // nobody under 18
  for (const question of ["microphone", "sex", "tajweed"])
    need(Object.hasOwn(text[question].choices, c[question] ?? ""), `This question needs one of the page's answers: ${question}`);
  need(c.riwayah === "hafs", "Only Hafs is recorded for now");       // the page shows Hafs text only
  need(c.agreed === true, "Nobody agreed to the policy");
}

// Returns the recording's code, the device's code and the ayat to count. Throws an error with refused = true.
export function check(bytes) {
  const files = unzip(bytes), names = files.map(([name]) => name);
  need(names[0] === "consent.json" && files[0][1].length <= 10_000 && new Set(names).size === names.length && names.length <= MOST + 1, "The zip is not from the page");
  let consent;
  try { consent = JSON.parse(files[0][1]); } catch { need(false, "consent.json can't be read"); }
  checkConsent(consent);
  const ayat = files.slice(1).map(([name, clip]) => {
    const id = name.match(/^(\w{3,6})_normal\.wav$/)?.[1];
    need(id && AYAT[consent.group].has(id), "The zip holds a file we didn't ask for");
    checkClip(name, clip);
    return id;
  });
  return { code: consent.code, device: consent.device, ayat: consent.group === "train" ? ayat : [] };
}
