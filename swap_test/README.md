# Letter-swap test

**Question:** when someone says ظ instead of ض, or س instead of ص, does the model report what was said, or "correct" it like autocorrect?

```
your voice -> model -> transcript -> look at one letter slot -> said ظ, model wrote ظ : caught
                                                             -> said ظ, model wrote ض : missed
```

## Step 1: record (about 40 short clips)

1. Download this repo and open `swap_test/record.html` in Chrome or Edge.
2. Record each clip, play it back, and record it again if the sound wasn't clear.
3. Press **Save all as zip**. Expect `swap_test_recordings.zip` with 40 WAV files.

The page sends nothing anywhere, and `.gitignore` keeps recordings out of git.

Many speakers merge ض and ظ in everyday speech, often without noticing. So before we trust these clips as labels, **someone qualified in tajweed must listen to the ض/ظ clips**, the correct ones and the swapped ones. We drop any clip they reject.

## Step 2: run the models

Unzip the recordings into `recordings/swap`, get the model (the command is at the top of `fast_test/run_hisnlabs.py`), then:

```
pip install numpy onnxruntime
python fast_test/run_hisnlabs.py recordings/swap scores_hisnlabs
```

It writes a CSV with the columns `clip,text`.

TinyASR needs only Node.js. Get it with the commands at the top of `swap_test/run_tinyasr.js`, then:

```
node swap_test/run_tinyasr.js recordings/swap scores_tinyasr
```

## Step 3: score

```
python swap_test/score.py scores_hisnlabs/transcripts_swap.csv
```

## How to read the result

We set the rule before seeing any numbers, so we can't bend it afterwards:

- **Swaps are easy:** a model catches at least 18 of 20 swaps, with at most 1 false alarm on the 20 correct clips. We then focus on fast recitation and madd.
- **The model autocorrects:** it catches swaps in ordinary words but misses many in ayat.
- **Anything else:** letter swaps stay in version 1.

This is one voice and 40 clips, so it's a first look, not proof. Even 18 of 20 fits a true rate anywhere from about 70% to 97%.

## Why it is built this way

- **Ordinary words use pairs like ضلّ (went astray) and ظلّ (remained).** Both are real words, so the model can't use its vocabulary to pick one. Every word sits in the same sentence frame, so the sentence gives no hint either.
- **Ayat are the opposite case.** The model may have memorised them. Comparing the two groups shows whether memory hides mistakes.
- **Both groups have the same mix of swaps,** so a difference between them isn't caused by one letter being harder.
- **Correct clips are recorded too.** A model that always reports a mistake would catch every swap and still be useless.
- **"Unclear" is counted separately.** If the model wrote a different letter or nothing, it neither caught nor missed the swap.
- **Audio is uncompressed, with noise filters off.** ص and س differ in fine detail that compression or filtering could blur.
- **Ayat are stored as numbers, not typed.** `build.py` takes the text from Tanzil's copy. The page never writes an ayah with a wrong letter; it only tells you which sound to change.

## What changed

The first version tested ح/ه. We replaced it with ض/ظ, which speakers are more likely to mix up. The new clips have new names (`w11` to `w15`, `a11` to `a15`), so old recordings can't be scored by mistake.

## Files

| File | Job |
|---|---|
| `phrases.json` | The 20 phrases. Edit this, then run `build.py` |
| `build.py` | Fetches ayah text and builds the two files below, here and in `fast_test` |
| `items.json`, `record.html` | Built files. Don't edit them |
| `template.html` | Source of both recording pages |
| `score.py`, `test_score.py` | Scoring and its tests: `cd swap_test && python -m unittest` |
