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
