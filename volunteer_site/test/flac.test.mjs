import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtempSync, writeFileSync, readFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createRequire} from "node:module";
import {checkFlac} from "../lib/handlers.mjs";

const {flac} = createRequire(import.meta.url)("../lib/flac.cjs");
const sound = (n, f) => Float32Array.from({length: n}, (_, i) => f(i));
const wanted = pcm => { const b = Buffer.alloc(pcm.length * 2); pcm.forEach((x, i) => b.writeInt16LE(Math.trunc(Math.max(-1, Math.min(1, x)) * 32767), i * 2)); return b; };
let ffmpeg = true;
try { execFileSync("ffmpeg", ["-version"], {stdio: "ignore"}); } catch { ffmpeg = false; }

const cases = {
  speech: sound(16000 * 3 + 123, i => 0.3 * Math.sin(i / 7) + 0.2 * Math.sin(i / 2.3) + (Math.random() - 0.5) * 0.05),
  clipped: sound(16000 * 2, () => Math.random() * 2.4 - 1.2),
  silence_then_sound: sound(9000, i => i < 5000 ? 0 : Math.sin(i / 3) * 0.5),
  longest: sound(16000 * 60, i => 0.4 * Math.sin(i / 11) * Math.sin(i / 3000)),
};

for (const [name, pcm] of Object.entries(cases)) {
  test(`${name}: FLAC decodes to exactly the WAV samples`, {skip: !ffmpeg && "ffmpeg is not installed"}, () => {
    const dir = mkdtempSync(join(tmpdir(), "flac-")), file = join(dir, "a.flac");
    writeFileSync(file, flac(pcm));
    const got = execFileSync("ffmpeg", ["-v", "error", "-err_detect", "crccheck+bitstream+explode", "-i", file, "-f", "s16le", "-"],
      {maxBuffer: 1 << 26});
    assert.ok(got.equals(wanted(pcm)));
  });
  test(`${name}: the function accepts the page's own FLAC`, () => checkFlac(flac(pcm), "a.flac"));
}

test("speech is smaller than WAV", () => assert.ok(flac(cases.speech).length < wanted(cases.speech).length));

test("the function refuses other files", () => {
  const good = flac(cases.speech);
  assert.throws(() => checkFlac(new TextEncoder().encode("RIFF....WAVEfmt "), "a"), /not a FLAC/);
  const fast = good.slice(); fast[18] = 0x0A; fast[19] = 0xC4;          // 44.1 kHz
  assert.throws(() => checkFlac(fast, "a"), /wrong format/);
  assert.throws(() => checkFlac(flac(sound(3000, i => Math.sin(i))), "a"), /wrong length/);
  assert.throws(() => checkFlac(flac(sound(16000 * 61, i => Math.sin(i))), "a"), /wrong length|not a FLAC/);
});

test("the built page is the current build, and its script parses", () => {
  const out = execFileSync("python3", ["-c", "import build; print(build.page(), end='')"], {cwd: new URL("..", import.meta.url).pathname, maxBuffer: 1 << 27}).toString();
  assert.equal(readFileSync(new URL("../site/index.html", import.meta.url), "utf8"), out, "run python3 volunteer_site/build.py");
  const script = out.split("<script>")[1].split("</script>")[0];
  assert.doesNotThrow(() => new Function(script));
  assert.ok(!/fetch\("upload", \{method: "POST", body: f/.test(script));
});
