# QuranMB: does the model listen, or guess?

[QuranMB.v2](https://huggingface.co/datasets/IqraEval/QuranMB.v2) has 1,642 clips of people who recite with
mistakes on purpose. **It is for testing only: never train on it, tune on it or change a setting because of it.**
Its clips, labels, transcripts and scores stay in `recordings/quranmb`, outside git. Its licence is CC BY-NC 4.0.

```
should be:  b a s a d a
said:       b a S a d a
model:      b a S a d a  -> said      it listened
            b a s a d a  -> expected  it guessed, or missed the mistake
            b a z a d a  -> other
```

**Status: scored.** Both models ran on all 1,642 clips. The scores stay outside git, like the experts' labels
(`labels_test.csv`), which need a Hugging Face sign-in. The check in rule 6 passed, and the challenge's own scorer gave
the same F1 and PER. These rules and the code of `symbols.py` and `listen_or_guess.py` were
written before any model was run, so that no score could influence them. `against_expected.py` needs no labels. It only
describes how the output differs from the expected sounds, so it can't show guessing.

## Rules

1. The 120 MB model runs unchanged and never gets the ayah. Its symbols are turned into the challenge's 68 by
   `symbols.py`. A vowel run counts as long or short, whatever its number of counts.
2. Listening or guessing: the expected and the real sounds are lined up first. The model's output is then lined up
   with both together. Matching either costs the same, so the method favours neither.
3. The capital vowels (`a` or `A`) follow from the neighbouring consonant, so they don't count as mistakes there.
4. Both models are compared only on consonants that ordinary spelling can show. Left out: hamza, w, y, n, l, vowels,
   doubling, and places where TinyASR writes ة. The report says how many mistakes that leaves out.
5. False alarms are correct consonants that the model got wrong.
6. F1 and PER follow the challenge's scorer, rewritten here because that code has no licence. Like the original, it
   doesn't count a sound that the model adds between two others as a false alarm. Before trusting an F1, check that the
   expected text scores about F1 0.0033 and PER 6.82%, as in the [paper](https://openreview.net/pdf?id=FboBikltbj).

## What the symbols can't carry over

| Ours | Theirs | Effect |
|---|---|---|
| Length of a madd in counts | long or short | a madd held too long or too short isn't measured |
| ۪ and ـ (imala) | none | always counted as wrong |
| ڇ (qalqala), ۜ (pause) | none | dropped |
| ٲ (eased hamza) | `<` | becomes a plain hamza |
| ؙ (faint u) | `u` | becomes a plain u |
| ں ۾ (hidden noon and meem) | `n` `m` | a noon that turns to meem before ب is `n` in theirs, so it counts as wrong |
| Sounds merged by tajweed | written apart | a correct merge between words counts as wrong |
| No word borders | a heavy vowel depends on its own word | some capitals differ at word borders |

So the 120 MB model can be marked wrong for correct tajweed. Its F1 is a cautious figure, and isn't on equal terms with
models that were trained on the challenge's own symbols.

## Run

```
python -m unittest discover -s quranmb
python quranmb/prepare.py recordings/quranmb
python fast_test/run_fastconformer.py recordings/quranmb/clips recordings/quranmb/muaalem
node swap_test/run_tinyasr.js recordings/quranmb/clips recordings/quranmb/tinyasr
python quranmb/against_expected.py references.csv muaalem.csv
python quranmb/listen_or_guess.py references.csv labels_test.csv muaalem.csv tinyasr.csv
```
