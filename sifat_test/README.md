# Sifat test: what do takrar and istitala tell us?

Muaalem v3.2 has one output for the letters and ten for the sifat. Two of them belong to one letter each: takrar to ر
and istitala to ض. The [paper](https://arxiv.org/html/2509.00094v2) (section 7) expects the model to miss a ر without
takrar and a ض without istitala, because it learned from correct recitation only.

**Question:** do these two outputs listen to the sound, or do they only repeat which letter the model wrote?

```
python sifat_test/run_heads.py recordings/fast scores_sifat/fast      # needs the model and a GPU
python sifat_test/listen.py mine scores_sifat/fast scores_sifat/swap
python sifat_test/listen.py quranmb recordings/quranmb scores_sifat/quranmb
python sifat_test/listen.py pairs scores_sifat/swap
python sifat_test/listen.py heavy scores_sifat/heavy
```

## How it is scored, written before any score was seen

1. For every consonant we compare two readings of the whole clip: the expected sifa there, and the other one. If the
   other one fits better, the output "objects". There is no margin and nothing is tuned.
2. ر that was said right, ض that was said right: an objection is a false alarm.
3. ر or ض that was really said as another letter, or left out: an objection is a caught mistake.
4. Each result is split by what the letter output wrote. Only an objection where the letter output wrote the expected
   letter adds something new. If that almost never happens on real mistakes, the output only repeats the letter.
5. We report counts. Small groups prove little.

## ض and ظ, also written before any score was seen

Istitala is a quality of ض, not a mistake. It is the only one of the ten sifat that tells ض from ظ. Moe's idea is that
the model confuses the two letters because it hears istitala badly. `pairs` tests this on the swap test, where the same
phrase was recorded with ض and with ظ:

- For each clip, does the letter output lean to ض or to ظ? Does the istitala output?
- Where the letter output is wrong, is istitala right? If so, istitala can help. If both are wrong together, the model
  doesn't hear the difference anywhere, and it needs recordings of both letters.
- The clips are one voice, and no teacher has checked that ض and ظ were said as planned. We report counts.

## Heavy and light ر, written before anything was recorded

The word check can't notice a ر that is heavy where it should be light, because both are written ر. Muaalem v3.2 has a trained
output for heavy and light. Muaalem FastConformer, the model in the app, has it untrained. Before training it we ask whether
v3.2 listens, or works out the answer from the neighbouring sounds.

`heavy.json` has 10 ayat with exactly one ر, 5 heavy and 5 light by the rules of quran-transcript, and none where the ر is
at the stop. `record.html` (built by `python swap_test/build.py`) asks for the ر said right, and for a heavy one
also said light on purpose. The ayah on the page is never changed.

- For each clip, two readings are compared: this ر heavy, or light. The other letters keep their own answer. No tuning.
- Changed while recording, before any clip was scored: a light ر said heavy (as in 101:2) is unnatural to say and hardly
  a real mistake. So only the 5 heavy ر are said the other way, and the 5 light ones only the right way: 15 clips.
- **It listens** if it notices at least 4 of the 5 flipped ر and objects to at most 1 of the 10 right ones. Then teaching
  this output to FastConformer is worth trying.
- **It guesses** if it notices 1 or none. Then v3.2 can't be the teacher. In between, we need more recordings.
- One voice, 15 clips. Someone who knows tajweed must confirm what was said. We report counts.

## What this can't show

None of our recordings has a ر with too much trill or with none, or a ض without istitala, checked by a teacher. So this
test can't say how well those mistakes are found. The model has only two answers for takrar, yes and no, so it has no way to say "too
much".

The recordings and scores are test data. Never train on them, and keep them out of git.
