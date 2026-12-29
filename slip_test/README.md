# Slip test: does the word checker notice real slips?

The first word test changed what the checker expects, so its mistakes were simulated. Here someone really recites with a
slip: a word forgotten, swapped, swapped with a similar one, or added. Five clips have no mistake: a word said twice,
going back, starting in the middle, or a long pause. The checker should mark nothing there.

- `slips.json`: the 18 clips. In s18 two words are forgotten, the ones after `word`. `ayah` is an id in `fast_test/ayat.json`, and `word` counts from 0.
- `record.html`: open it in a browser, record, and save the zip. Nothing is sent anywhere. Build it with
  `python swap_test/build.py`.

The slips are ones that still sound like a sentence, because those are easy to make and hard to notice.

The page always shows the ayah unchanged and only describes the slip. The recordings are test data: never train or tune
on them, and keep them out of git.

## How each clip is scored, written before any recording

The word rules are those of `word_test/README.md`, unchanged.

- **Forgotten, swapped, similar:** caught if a mark is on the green word. In s18, on one of the two skipped words.
- **Repeated words in 90:17 (s04, s18):** if two readings line up equally well, a mark that fits either one is right.
- **Added:** caught if an "added word" mark is beside the green word.
- **No mistake (s13 to s17):** there should be no mark. Only a pause (s17) is handled today. For the others we write down
  what the checker does.
- Any other mark is a false alarm.

## The second list: the real test of the new rules

The first 18 clips helped to make `word_test/follow.py`, so they can't show how good it is. `slips_2.json` has 16 new
clips for that (`record_2.html`, saved as `slip_test_2_recordings.zip`). It uses the same ayat with other words and other slips. **Written before any of them was
recorded:**

- The rules of `follow.py` stay as they are. Scoring: `python word_test/follow.py --slips scores_slip_2 slips_2.json`.
- **Forgotten, swapped, similar:** caught if the green word is marked. **Added:** caught if an "added word" mark is right
  before or after the green word. Every other mark is false. `word` counts written words from 0.
- **Similar words** (t08 to t10) are the letter rule's job, so its result is shown next to the word rule's.
- t04 and t05 forget a word and then say the next one twice, the weak spot we found in simulations. t11 adds a word of
  two consonants, which the word rule can't catch by design. We expect misses there.
- t15 is a mistake that the reciter corrects, so there should be no mark.
- One voice and 16 clips: we report counts, not percentages.
