# Ayat for learning ض and ظ

`ayat.json` lists 32 ayat, in 4 sets of 8, for ordinary people to recite correctly, with or without tajweed. It holds surah and
ayah numbers only. The text comes from quran-transcript, which carries the Tanzil text.

Sets 1 and 2 begin with pairs that need no planned mistake: the Quran itself has nearly the same word once with ض and once with ظ,
as in Al-Qiyamah 75:22 and 75:23. The model can lean on the word less there. It still gets the rest of the ayah as a hint.

- `python daad_zaa/check_ayat.py` checks that none is a test ayah of ours, a sajda ayah, or already in the volunteers' sets.
- `python daad_zaa/check_ayat.py recordings/quranmb` also lists any that share a passage with QuranMB.
- Someone qualified listens to every clip and writes the letter that was said. The ayah alone is not a label.
- The model is judged on recitation only. A voice is for training or for testing, never both.

`dal_ta` is one more set of 8, for د and ت. Both models often write ت for a correct د: Muaalem FastConformer in 101 of 474 on
QuranMB, Muaalem v3.2 in 108 of 474. The set is rich in both letters, above all in د with sukun.

Open: Al-Fatihah 1:7, Al-Waqi'ah 56:43 and perhaps 56:30 share a passage with QuranMB, our test. Replace them before anyone records
these sets. The 8 `dal_ta` ayat still have to be compared with QuranMB.
