# Sifat test: what do takrar and istitala tell us?

Muaalem v3.2 has one output for the letters and ten for the sifat. Two of them belong to one letter each: takrar to ر
and istitala to ض. The [paper](https://arxiv.org/html/2509.00094v2) (section 7) expects the model to miss a ر without
takrar and a ض without istitala, because it learned from correct recitation only.

**Question:** do these two outputs listen to the sound, or do they only repeat which letter the model wrote?

```
python sifat_test/run_heads.py recordings/fast scores_sifat/fast      # needs the model and a GPU
python sifat_test/listen.py mine scores_sifat/fast scores_sifat/swap
python sifat_test/listen.py quranmb recordings/quranmb scores_sifat/quranmb
```

## How it is scored, written before any score was seen

1. For every consonant we compare two readings of the whole clip: the expected sifa there, and the other one. If the
   other one fits better, the output "objects". There is no margin and nothing is tuned.
2. ر that was said right, ض that was said right: an objection is a false alarm.
3. ر or ض that was really said as another letter, or left out: an objection is a caught mistake.
4. Each result is split by what the letter output wrote. Only an objection where the letter output wrote the expected
   letter adds something new. If that almost never happens on real mistakes, the output only repeats the letter.
5. We report counts. Small groups prove little.

## What this can't show

None of our recordings has a ر with too much trill or with none, or a ض without istitala, checked by a teacher. So this
test can't say how well those mistakes are found. The model has only two answers for takrar, yes and no, so it has no way to say "too
much".

The recordings and scores are test data. Never train on them, and keep them out of git.
