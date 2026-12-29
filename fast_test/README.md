# Fast recitation test

**Question:** when someone recites correctly but fast, how often does the checker wrongly say "mistake"? And does starting from the ayah help?

```
Way 1: audio -> free transcript -> compare with the ayah -> any difference is a mistake
Way 2: audio + ayah -> for each sound: does it fit better than the mistakes people make there?
                       clearly yes -> correct | clearly no -> mistake | close -> "check with a teacher"
```

## Step 1: record (40 clips)

Open `fast_test/record.html` in Chrome or Edge. Recite each of the 20 ayat twice, correctly both times: once at normal speed, then fast. Play each clip back. Expect `fast_test_recordings.zip`.

**Other volunteers** use `fast_test/record_others.html`. It has the same 40 clips, but first shows a consent text and asks which microphone they use. The text is in `consent_text.json`. After Moe has read the Arabic, set `arabic_checked` to `true` and run `swap_test/build.py`, which removes the draft warning.

## Step 2: get the model's scores

Unzip the recordings into `recordings/fast`, get the model (the command is at the top of `run_hisnlabs.py`), then:

```
pip install numpy onnxruntime
python fast_test/run_hisnlabs.py recordings/fast scores_hisnlabs
```

It writes one file per clip, holding how likely the model thinks each sound is in each 20 ms slice. Use the same output folder for the swap clips, so step 3 sees both.

To compare with the larger teacher model, Muaalem, get it with the command at the top of `run_muaalem.py`. Then use a separate environment with a GPU build of PyTorch, and its own output folder:

```
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install transformers==5.27.1 numpy
python fast_test/run_muaalem.py recordings/fast scores_muaalem
```

It gives one row per 40 ms instead of 20 ms. `compare.py` reads both the same way.

Muaalem's author also has a smaller model that runs in a browser. The command to get it is at the top of `run_fastconformer.py`. It needs no GPU:

```
pip install ai-edge-litert==2.5.0 numpy
python fast_test/run_fastconformer.py recordings/fast scores_fastconformer_int8
```

## Step 3: compare the two ways

```
pip install numpy
python fast_test/compare.py scores_hisnlabs
```

It reports false alarms on the correct clips, and swaps caught on the [letter-swap clips](../swap_test/README.md). Read both together: a checker that never flags anything has no false alarms, and catches nothing.

A word model such as TinyASR writes spelling, not sounds, so `compare.py` can't read it. To compare it with the others on exactly the same letters:

```
python fast_test/compare_letters.py scores_tinyasr/transcripts_fast.csv scores_hisnlabs/transcripts_fast.csv
```

Few errors on correct ayat isn't enough to choose a model: one that corrects mistakes by itself also scores well here. Read it together with the letter-swap test.

## Why it is built this way

- **The same ayah at two speeds.** Voice, microphone and text stay the same, so a difference comes from the speed.
- **The same model scores for both ways.** We compare two ways of deciding, not two models.
- **Way 2 looks at every possible timing.** Fast sounds run together, so we don't guess where one ends. This uses CTC forward-backward, and the idea is called Goodness of Pronunciation.
- **Way 2 may say "unsure".** One reading must be about 20 times more likely than the other before it decides. We set that number before seeing results, and must not tune it on these clips.
- **A sound that isn't a known likely mistake gives "unsure", not "mistake".**
- **Some places have two correct sounds.** [exceptions.json](../exceptions.json) lists them with the reason and source, and the checker accepts either.
- **Length is ignored here.** Madd needs its own test.

## Limits

- Way 2 can't help if the model itself hears the wrong sound with confidence.
- Only consonants are checked, not short vowels.
- In the swap test, way 1 gets credit for any flag on the swapped letter, and way 2 only for naming the right swap. This slightly favours way 1.
- The list of likely mistakes in `compare.py` is ours. A tajweed reviewer must confirm it, and that the "correct" clips really are correct.
- One voice is a first look, not proof.
