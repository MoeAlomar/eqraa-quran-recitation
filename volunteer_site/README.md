# The volunteer page on Netlify

The same page as `fast_test/record_others.html`, served by Netlify at eqraa.website, with each person's clips saved
to a private Hugging Face dataset. Nothing runs on a server of our own.

```mermaid
flowchart LR
  P[Phone or computer: index.html] -- FLAC clips, in parts --> U[/upload: Netlify function/]
  U -- HF_TOKEN, never sent to the page --> D[(Private dataset: MoeAlomar/eqraa-recordings)]
  U -- devices, deleted codes, counts --> B[(Netlify Blobs)]
  P -- counts / delete by code --> C[/counts, /recordings/CODE/]
```

## What changes from the self-hosted server

- **Clips are FLAC, not WAV.** FLAC is lossless: a clip decodes to exactly the same 16 kHz, mono, 16-bit samples the WAV held,
  at about half the size. `lib/flac.cjs` is a small encoder written for the page, and the tests decode its output with
  ffmpeg and compare every sample.
- **Clips go in parts.** Netlify refuses a request over 6 MB, so the page sends clips in parts of about 3.5 MB.
  Each part is one commit to the dataset: `recordings/<code>/consent.json` and `recordings/<code>/<ayah>_<speed>.flac`.
- **The checks are the same as `collect/server.py`:** only the page's own files, the policy version on the page, Hafs only,
  at most 30 clips per person, one set from each device, and anyone with the code may delete their recordings.
- **No internet address is ever saved.** The hourly limit (300 uploads by default, `UPLOADS_PER_HOUR`) is for the whole
  site, so it needs no address.
- **Deleting** removes the person's folder from the dataset and then squashes the dataset's history, so the old files
  are not kept in an earlier commit.

## Setting it up

1. On Hugging Face, make a **private** dataset, `MoeAlomar/eqraa-recordings`, and a fine-grained token that can write to it.
2. On Netlify, import this repository. `netlify.toml` already says what to build. In Site configuration > Environment variables,
   add `HF_TOKEN` with the token (mark it as a secret). `HF_DATASET` can name another dataset.
3. Add the domain eqraa.website to the site, and in Namecheap's Advanced DNS point it at Netlify as Netlify shows.

Netlify Blobs needs no setup.

## Changing the page

Edit `fast_test/record_others.html` (or the files that `swap_test/build.py` builds it from), then run

```
python3 volunteer_site/build.py
cd volunteer_site && npm install && npm test
```

`build.py` stops if a part of the page it changes has moved, so a change can't slip through half done.

## Getting the recordings

```
huggingface-cli download MoeAlomar/eqraa-recordings --repo-type dataset --local-dir recordings/hf
```

`recordings/` is in `.gitignore`. Each folder is one person, and its `consent.json` says what they agreed to.
