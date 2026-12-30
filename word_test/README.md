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

## Second version of the rules: `follow.py`

Real recordings with slips (`slip_test/`) showed that the model heard every slip we checked, and that the rules above
were the weak part. Three things changed. They were chosen from those 18 clips, so **those clips can't show how good the
new rules are.** That needs new recordings.

1. **Written words.** Every written word is judged on its own, also when tajweed joins it to the next one. A long sound
   shared by two words belongs to the second.
2. **Repeats.** The reciter may go back to the start of any earlier word. A word said more than once is judged by its best
   reading, so someone who corrects a mistake gets no mark.
3. **Late start.** Starting at the third word or later isn't a mistake. If only the first word is missing, it is forgotten.

Going back and starting late each cost 4.5 points (`JUMP`), where a match gives 1 and any difference costs 1. That is a
little more than an added word of 3 consonants, so an added word that is almost like the one before it is still marked.
A late start that skips only a few consonants is therefore marked too: a false alarm is better than a missed mistake.

A word with **one consonant** is now marked if nothing was heard in its place. A different consonant there is left to the
letter rule. Similar words are also left to the letter rule. The value of `JUMP` was fixed before any real transcript was
scored, and no other values were tried on one.

`follow.py` counts the marks on unchanged recordings with the old and the new rules. It also cuts and copies real
transcripts to simulate repeats, late starts and forgotten words. A real pause or restart also changes the sounds, and
that isn't simulated.

On a perfect transcript of our 68 ayat, with five random places in each: no mark after any repeat (1,020 of 1,020) or on
an unchanged ayah (68 of 68), no mark after 324 of 340 late starts, and 325 of 340 forgotten words caught.

## Similar words: `similar.py`

No training. The transcript is compared with the ayah, and with the words of the Quran:

```
the ayah has:   ي ع م ل
transcript:     ي ف ع ل   -> another word of the Quran, so the whole word is marked
```

Today a similar word gets a mark only on the letters that differ. If the reciter's word only **adds** one or two letters, as in
عليهم for عليه, nothing is marked. **The rule, written before any real transcript was scored with it:**

1. The word rule of `follow.py` comes first and is unchanged.
2. For every other word, take what was heard in its place: from its first to its last consonant, and also with the one or two extra
   consonants before or after it.
3. If that isn't a correct sound of the expected word, has 3 consonants or more, and is the sound of any word in the Quran, the whole
   word is marked. Otherwise the letters are marked as before.
4. Tajweed is never judged: a word's correct sounds include stopping or going on, tanween or noon said plainly, and noon before ب
   as meem.
5. An extra sound that is correct for the word or its neighbour is ignored. One extra sound marks one word, not two.
6. A word that was also said correctly in a repeat gets no new mark.

`forms.json` holds the consonants of every word in the Quran, from quran-transcript (`--build`). A swap with a word that isn't in the
Quran still gets letter marks only, and words that differ only in vowels are the vowel rule's job.

The similar words in the test are simulated: the audio is real, and the checker expects another word. What was really said is then
always a word of the Quran, which flatters the rule a little. The rules of `follow.py` stay as they are for the 16 new clips, and
both versions are scored on them.

**Result** (6a477bd, Muaalem FastConformer, rule unchanged after it). "Any mark" counts a marked letter too.

| | Similar words, whole word marked | Similar words, any mark | Correct words, whole word marked | Correct words, any mark |
|---|---|---|---|---|
| QuranMB | 850 to 2,515 of 2,758 | 2,713 to 2,751 | 49 to 186 of 4,182 | 531 to 556 |
| Moe, normal | 21 to 90 of 95 | 93 to 95 | 0 to 2 of 137 | 8 to 9 |
| Moe, fast | 21 to 93 of 95 | 93 to 95 | 0 to 2 of 137 | 9 to 9 |
| al-Qahtani | 18 to 82 of 83 | 81 to 83 | 0 to 0 of 123 | 2 to 2 |

So most similar words already had a marked letter. The rule turns it into a marked word, and it does the same to some letters that the
model misheard in correct words. On the 4 real similar slips, whole words went from 0 to 3, and any mark from 3 to 4. In one of
them the next word is marked too. The 5 clips without a mistake got the same marks as before.

## One rule for every mistake: `verse.py`

Moe's decision (2026-12-30): what was heard is compared with **the ayah being recited and nothing else**, and any mistake makes the
whole word wrong. `verse.py` replaces the idea of `similar.py`, which used the words of the whole Quran. **Written before any score:**

1. Lining up, repeats, late starts, forgotten and added words are those of `follow.py`.
2. A word is wrong if a consonant differs or is missing, if one or two consonants were added to it, or if another vowel was heard on
   one of its consonants. A vowel that the model didn't write is not a mistake.
3. Extra consonants between two words belong to the word before, but و ف ب ل س belong to the word after, because those letters are
   joined to the front of words.
4. Tajweed is never judged: every correct way of saying the word or its neighbour is accepted, as in `similar.py`.
5. A word said more than once is right if one of its readings is.
6. Every mark keeps its reason (what was expected and what was heard), so the app can explain it.

In QuranMB a word counts as said wrong if the experts marked another consonant or vowel, a missing one, or an added one in it. Words
where only the length or the doubling differs are left out, because the rule doesn't judge them.

**Result** (Muaalem FastConformer). The rule is from 1adea48. 346cc2c also accepts a hidden noon inside a word when it is said
plainly, and the counts are from after that. Before it they were 1,076 of 1,442 and 656 of 3,839. "Before" is a whole word marked by the rule of `follow.py`.

| | Before | After |
|---|---|---|
| QuranMB, words said wrong: marked | 90 of 1,442 | 1,073 of 1,442 (74.4%) |
| of them only a letter / only a vowel / both (at 1adea48) | 50 of 975 / 3 of 281 / 37 of 186 | 753 / 199 / 124 |
| QuranMB, words said right: marked | 43 of 3,839 | 634 of 3,839 (16.5%) |
| Moe, normal and fast, words said right: marked | 0 of 274 | 17 of 274 |
| al-Qahtani, words said right: marked | 0 of 123 | 1 of 123 |

The app already underlined many of these letters and vowels before, without marking the word. The comparison takes about 1 ms.
All 4 similar slips are marked, and 1 of the 5 slip clips without a mistake is marked wrongly.
