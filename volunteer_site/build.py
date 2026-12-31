"""Build the Netlify copy of the volunteer page, and the plan the functions check uploads against.

    python3 volunteer_site/build.py

The page is fast_test/record_others.html with three changes: clips are lossless FLAC instead of WAV
(the same samples, about half the size), they go to /upload in parts under Netlify's 6 MB limit, and
playback uses audio/flac. Run it again after record_others.html or the volunteer files change.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAST = HERE.parent / "fast_test"

SEND = '''// Clips go in parts under Netlify's 6 MB limit. Each part is one commit to the dataset.
async function sendParts() {
  const names = clips.filter(c => takes.has(c.name)).map(c => c.name);
  let part = [], size = 0, r = null;
  const post = async () => {
    const d = new FormData();
    d.append("consent", JSON.stringify(consent));
    for (const n of part) d.append("clip", new Blob([takes.get(n)], {type: "audio/flac"}), `${n}.flac`);
    r = await fetch("upload", {method: "POST", body: d});
    part = []; size = 0;
    return r.ok;
  };
  for (const n of names) {
    if (part.length && size + takes.get(n).length > 3_500_000 && !await post()) return r;
    part.push(n); size += takes.get(n).length;
  }
  if (part.length) await post();
  return r;
}
'''

CHANGES = [
    ("return {bytes: wav(pcm), peak};", "return {bytes: flac(pcm), peak};"),
    ("function wav(pcm) {", "FLAC\nfunction wav(pcm) {"),
    ("...clips.filter(c => takes.has(c.name)).map(c => [`${c.name}.wav`, takes.get(c.name)])];",
     "...clips.filter(c => takes.has(c.name)).map(c => [`${c.name}.flac`, takes.get(c.name)])];"),
    ('{type: "audio/wav"}', '{type: "audio/flac"}'),
    ('const r = await fetch("upload", {method: "POST", body: f, headers: {"Content-Type": "application/zip"}});',
     "const r = await sendParts();"),
    ('$("share").onclick = async () => {', SEND + '$("share").onclick = async () => {'),
    ("const takes = new Map();            // clip name -> WAV bytes", "const takes = new Map();            // clip name -> FLAC bytes"),
]


def page():
    html = (FAST / "record_others.html").read_text(encoding="utf-8")
    encoder = (HERE / "lib/flac.cjs").read_text(encoding="utf-8").replace(
        'if (typeof module === "object") module.exports = {flac};\n', "")
    for old, new in CHANGES:
        if html.count(old) != 1:
            raise SystemExit(f"record_others.html changed, so this no longer fits: {old[:60]}")
        html = html.replace(old, new.replace("FLAC\n", encoder) if new.startswith("FLAC\n") else new)
    return html


def plan():
    text = json.loads((FAST / "volunteer_text.json").read_text(encoding="utf-8"))
    ayat = json.loads((FAST / "volunteer_ayat.json").read_text(encoding="utf-8"))
    return {"version": text["version"],
            "choices": {q: list(text[q]["choices"]) for q in ("age", "tajweed")},
            "train": [f"{s:03}{a:03}" for s, a in ayat["train"]],
            "test": ayat["test"]}


if __name__ == "__main__":
    (HERE / "site").mkdir(exist_ok=True)
    (HERE / "site/index.html").write_text(page(), encoding="utf-8")
    (HERE / "lib/plan.mjs").write_text("// Written by build.py from fast_test/volunteer_text.json and volunteer_ayat.json.\nexport default "
                                       + json.dumps(plan(), separators=(",", ":")) + ";\n", encoding="utf-8")
    print("Wrote volunteer_site/site/index.html and volunteer_site/lib/plan.mjs")
