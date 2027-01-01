# Collecting recordings

The volunteers' page, and the small receiver that keeps their recordings.

```
phone <--the page-- Cloudflare (eqraa.website)
phone --small zips--> worker.mjs on Cloudflare --> private Hugging Face bucket --> our PC
phone --a message---> worker.mjs on Cloudflare --> email
```

- **`worker.mjs`** runs on Cloudflare (a Worker). Only it knows the key to the bucket. The page never sees it. A free Worker gets 10 ms of computing for each request, and saving one upload takes about 130 ms, so the work runs in a Durable Object, which gets 30 seconds and is also free.
- **`receive.mjs`** answers the page: it takes recordings, deletes one by its code, says how many recordings each ayah has, and turns a message from the form into an email. It has no address for listing or downloading recordings.
- **`check.mjs`** accepts only what our page makes: the right clip names, at most 30 clips, WAV format and lengths, and a tick on the current policy.
- **`gearhash.mjs`** replaces one package of the Hugging Face library that Cloudflare can't run.
- **`fetch.py`** copies the recordings to the PC, and applies deletions there too.

One person's clips travel in zips of up to 4 MB. Small pieces suit slow phones.
We use a bucket and not a dataset, because a dataset keeps old versions. A file deleted from a bucket is gone.

## Put it online

1. On Hugging Face, create a **private** bucket, and a fine-grained access token that can write to that bucket only.
2. In Cloudflare, create a Worker from this repository, named `eqraa-website`, with `collect` as its path and `npx wrangler deploy --config wrangler.jsonc` as the deploy command. `wrangler.jsonc` holds the settings. Every push to its production branch then goes online by itself.
3. In the Worker's settings, add two secrets: `HF_TOKEN`, and `SUPPORT_INBOX`, the inbox that gets the messages. They never go in the code.
4. For the emails, the domain must be on Cloudflare with Email Routing on, and `SUPPORT_INBOX` must be a verified destination address.

The free plan allows 100,000 requests a day to the Worker. Showing the page itself is free and has no limit.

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
