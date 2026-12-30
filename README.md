# Eqraa (إقرأ)

Finds pronunciation mistakes in Quran recitation, in the browser. Audio never leaves your device.

Status: early testing. Nothing here is a replacement for a qualified teacher.

- [The app](app/README.md): recite an ayah and see the mistakes. First version, on your own computer.
- [Letter-swap test](swap_test/README.md): do existing models notice ض/ظ and ص/س swaps, or hide them?
- [Slip test](slip_test/README.md): does the word checker notice words that are really forgotten, swapped or added?
- [Fast recitation test](fast_test/README.md): how many false alarms does correct but fast recitation cause?
- [QuranMB test](quranmb/README.md): do the models listen, or guess the usual sound?
- [Collecting recordings](collect/README.md): the small server that receives volunteers' recordings.
- [Browser check](browser_check/README.md): does the model run inside a web page, with nothing sent anywhere?

## Credits

Eqraa stands on the work of others, above all the Quran Muaalem project. Its authors designed a script that writes the sounds of the
Quran together with the tajweed rules, and trained models that listen for them. Our word and tajweed checks start from what their model writes.

- **Paper:** Abdullah Abdelfattah, Mahmoud I. Khalil and Hazem Abbas, *Automatic Pronunciation Error Detection and Correction of the Holy
  Quran's Learners Using Deep Learning*, [arXiv:2509.00094](https://arxiv.org/abs/2509.00094).
- **Model:** [muaalem-fastconformer-base-v1](https://huggingface.co/obadx/muaalem-fastconformer-base-v1) by obadx, used unchanged, under the
  Quran Muaalem License 1.1.
- **Sounds and tajweed rules of each ayah:** the `quran-transcript` package, from the same author.
- **Quran text:** [Tanzil Project](https://tanzil.net), Uthmani 1.1, CC BY 3.0, used unchanged.
