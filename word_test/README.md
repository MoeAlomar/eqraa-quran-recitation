# Can the checker catch a forgotten, added or swapped word?

Version 1 is for revising from memory, so it should catch wrong words first. This test uses recordings we already have.
The recording stays the same, and we change what the checker **expects**:

| We change the expected words | It is as if the reciter |
|---|---|
| put in an extra word | forgot that word |
| take a word out | added that word |
| put another word in its place | swapped it |

The changed list exists only in memory, as sounds. It is never written, printed or shown as text. The Quran text and its
sounds come from `quran-transcript`, unchanged.

**These are simulated mistakes.** Someone who really forgets also pauses, repeats and starts again. This doesn't test that.

## Rules, fixed before any result

1. **Transcript.** The model's best symbol in every frame, consonants only. Vowels and madd aren't compared.
2. **Lining up.** The whole transcript is lined up with all the expected consonants: +1 for a match, -1 for a different
   consonant, a missing one or an extra one.
3. **Wrong word** (forgotten or swapped): over half of its consonants don't match. The app doesn't say which of the two.
4. **Added word:** 3 or more consonants in a row that belong to no expected word.
5. **Short words.** A word with one consonant is never judged, so it counts as missed. With two, both must be wrong. An
   added word with one or two consonants can't be caught.
6. **Joined words.** Words that tajweed joins are written as one in the sounds, so they count as one word. A consonant
   shared by two words belongs to the first.
7. **Changes.** One of each kind for each recording, picked by a fixed random seed. An ayah gets the same changes in every
   reading of ours. In QuranMB each clip gets its own. The other words come from the same sura and never have the same
   consonants as the word they replace or stand beside.
8. **Similar words** are a separate, harder group: 1 or 2 consonants differ, and both words have at least 3. They come from
   the whole Quran, because a short sura has too few. They are also checked with the letter rule of `quranmb/marks.py`.
9. **Caught** means that the mark is on the right word. For an added word, it is in that gap or in one of the two words
   beside it. A new mark somewhere else is a **wrong place**. Marks that the unchanged clip already had don't count.
10. No setting is tuned and no other values are tried. The rules were tried once before with a perfect transcript
    (`--perfect`), which found a bug in the code, but no rule was changed after that.

The QuranMB speakers make real letter mistakes, so there some marks on unchanged words may be right. The words whose
consonants the experts marked as correct are shown separately. No clip is left out of the 1,143 with a matched text.

**Found after the run (code unchanged):** rule 9 is not fully true. If the changed word was already marked in the unchanged
clip, it still counts as caught, and so does an earlier "added" mark at that spot. This can only help the QuranMB numbers,
where 2.7% of the words were already marked. Our own clips had no such marks.

## Run

```
python -m unittest discover -s word_test
python word_test/words.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani --quranmb recordings/quranmb recordings/quranmb/muaalem --perfect
python word_test/words.py scores_fastconformer_int8 scores_fastconformer_int8_qahtani --quranmb recordings/quranmb recordings/quranmb/muaalem
```

`--perfect` shows the best that the rules can do, as if the model heard every sound correctly.

## What real revision needs and this doesn't handle

- Repeating a word, or going back a few words: it would look like added words.
- Stopping in the middle of an ayah and starting again.
- Several ayat in a row, and skipping a whole ayah.
- Starting in the middle of an ayah.
- Jumping to a similar ayah.
- Stopping in the middle also changes the sounds (the stopping form of the word).
- A short word (one or two consonants) that is added, and words that differ only in vowels.
