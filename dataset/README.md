# From recordings to a dataset

```
collect/fetch.py -> sort_clips.py -> listen_page.py -> make_tables.py
the zips            unpack, measure,  a person hears    clips.csv and ra.csv
                    run the model     and labels
```

1. `python dataset/sort_clips.py` unpacks each person's zip, notes clips that are silent, distorted, noisy or cut off, and writes down
   where Muaalem FastConformer hears something else than the ayah.
2. `python dataset/listen_page.py` opens a page on this computer only. Tap the word that was said wrong, then the letter or vowel.
   A second mode asks whether each ر was heavy or light.
3. `python dataset/make_tables.py` writes the two tables into `recordings/dataset/`.

- **Test voices:** a person hears every clip, and the page never shows a hint from the model. Otherwise we would never find the mistakes that the model misses.
- **Training voices:** a person hears the clips where the model disagrees or the sound has a note, and one in ten of the others.
- The label is what was really said, not the ayah. If a training clip has something that can't be written down as a changed sound, it is left out.
- `exact` in `clips.csv` says whether the model wrote every sound as expected, also the lengths and tajweed signs. For the other clips these
  are only assumed, so don't train tajweed on them.
- Nothing here has a name, only the code of the recording. Everything is in `recordings/`, which stays out of git. When someone deletes their
  recordings, `collect/fetch.py` removes their folder. Then run step 3 again.
- The limits for "noisy" and the other notes are a first guess. Check them on real clips.

`python -m unittest discover dataset` tests it with made-up voices.
