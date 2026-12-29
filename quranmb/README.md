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

## Rules for the app's checker (way 2)

Way 2 needs the expected sounds in the model's own symbols, with madd counts, so each text is first found in our Tanzil
copy. These rules were written after the scores above were seen, but before any way 2 score. Nothing is tuned here:
MARGIN and the LIKELY list are the app's.

1. `match.py` looks for each text as whole words of one ayah. The consonants must be equal after tajweed's joining,
   ignoring doubling. Only the hamza of a first "al", and ة or tanween at the stop, may differ. With several passages, the
   one with the fewest differences wins, vowels included. A tie or no match leaves the text out. It matched 67 of the 97
   texts, which is 1,143 of the 1,642 clips.
2. The expected sounds are the app's: correct tajweed, stopping at the end. A consonant is judged if both sides have it.
   Way 1 is counted on the same consonants.
3. Real mistakes are counted in three groups: swaps in the LIKELY list, other swaps, and consonants left out. Way 2 can
   only call the first group wrong. For the others the best it can say is "unsure". It can't see added sounds or doubling:
   places where only the doubling differs are left out and counted.
4. The speakers may not use tajweed, and may not stop at the end. So everything is shown four times: with all consonants,
   without those that follow a noon with no vowel or are joined to the one before, without the last one, and without both.
   A hidden noon or meem is never judged by the checker.
5. A warning is real if the experts marked any swap or a missing consonant there, whichever letter way 2 names.

## Rule for the two methods together

GOP alone (way 2) rarely calls a correct letter wrong, but it also catches few mistakes. `marks.py` tests one combined
rule, with no variants and no other thresholds:

- **red**: GOP says wrong
- **yellow**: GOP says unsure, and transcribe-and-compare (way 1) says wrong for the same consonant
- **nothing**: everything else

It uses the clips, consonants and groups of mistakes above. The rule was written before its result was seen, but **the
QuranMB results of each method alone were already known when it was chosen**, so this isn't a fully clean test. New
voices have to confirm it. Words are counted by the spaces in the expected sounds, so words that tajweed joins count as
one. A word is correct if all its judged consonants are: vowels and madd aren't checked.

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
python quranmb/match.py recordings/quranmb
python quranmb/way2.py recordings/quranmb recordings/quranmb/muaalem
python quranmb/marks.py recordings/quranmb recordings/quranmb/muaalem
python quranmb/marks.py --correct scores_fastconformer_int8
```
