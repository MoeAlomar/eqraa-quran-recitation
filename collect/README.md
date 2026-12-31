# Collecting recordings

The volunteers' page, and the small receiver that keeps their recordings.

```
phone <--the page-- Netlify (eqraa.website)
phone --small zips--> receive.mjs on Netlify --> private Hugging Face bucket --> our PC
```

- **`functions/recordings.mjs`** is the Netlify function. Only it knows the key to the bucket. The page never sees it.
- **`receive.mjs`** answers the page: it takes recordings, deletes one by its code, and says how many recordings each ayah has. It has no address for listing or downloading recordings.
- **`check.mjs`** accepts only what our page makes: the right clip names, at most 30 clips, WAV format and lengths, and a tick on the current policy.
- **`fetch.py`** copies the recordings to the PC, and applies deletions there too.

One person's clips travel in zips of up to 4 MB, because Netlify takes about 4.5 MB in one request. Small pieces also suit slow phones.
We use a bucket and not a dataset, because a dataset keeps old versions. A file deleted from a bucket is gone.

## Put it online

1. On Hugging Face, create a **private** bucket, and a fine-grained access token that can write to that bucket only.
2. In the Netlify project, set `HF_BUCKET` (`name/bucket`) and `HF_TOKEN` (as a secret). The key never goes in the code.
3. From a computer that is signed in to Netlify, in a fresh clone of this project, so that nothing private can be uploaded:

```
npx netlify-cli deploy --build --prod
```

The free plan gives 300 credits a month, and each `--prod` deploy costs 15. So we deploy by hand, not at every push. Without `--prod` it is a free preview.

## Get the recordings

```
pip install huggingface_hub && hf auth login
python collect/fetch.py NAME/eqraa-recordings
```

## Rules we keep

- Run `fetch.py` at least once a week. After someone deletes a recording, the page says our copy goes within a week.
- Copies of `recordings/volunteers` made anywhere else, such as backups, must follow deletions too.
- Listen before using a clip. The receiver checks the format, not the recitation, and anyone can open the link.
- We save no internet addresses.
- The policy says the project is charitable and never commercial. That covers any app that uses a model trained on these recordings.

## Test it on one computer

```
cd collect && node --test test.mjs && python -m unittest
node local.mjs 8000
```

In another window: `node browser_check/test_recorder.js . http://localhost:8000/`. Nothing leaves the computer: `local.mjs` keeps recordings in memory only.
