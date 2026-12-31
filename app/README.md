# The app, first version

Pick ayat from the last thirtieth of the Quran, recite them, and see which words and letters the model heard differently.
Everything runs inside the page: after loading, the browser refuses to let the page load or send data (fetch, forms, images, WebSocket).
It can't block opening another address or WebRTC, and the page uses neither.

```
microphone -> Muaalem FastConformer -> consonants heard -> rules of word_test/verse.py -> marks
```

- **Red word:** forgotten, or something in it was heard differently from the ayah: a consonant, a vowel, or an added sound. Tapping it
  says what was heard. A vowel that wasn't heard is never marked, and neither is saying a word with or without tajweed.
  **"كلمة زائدة":** an added word. GOP isn't in the page.
- Repeats, restarts and starting at the third word or later aren't mistakes. Grey words were skipped by a late start,
  or come after the ayah where the reciter stopped. The page then says which ayat were not recited.
- Whatever comes before the first word isn't marked, because it may be the isti'adha or the basmala.

**It doesn't check** madd or other tajweed rules, and it will make mistakes. It isn't a replacement for a teacher.
Reciting two ayat in one breath changes the end of the first one, so a letter there may be marked wrongly.

## Run it

Get the model with the command at the top of `fast_test/run_fastconformer.py`, and run `npm install` in `browser_check`.
Then `python app/serve.py` opens it at http://localhost:8765, on this computer only.
On Windows you can double-click `app\start.cmd`.

## Put it online

`app/host.sh` gets the app and the model on a Linux server and serves them on port 8080 (`app/Caddyfile`). The command is at its top.
The server only hands out files; recordings never reach it. A first visit downloads about 133 MB. If the connection is lost, the download goes on where it stopped.

- `follow.js`: the rules, checked against the Python ones with `cases.json` and `verse_cases.json`
  (`build.py --cases`). `node --test app/test_follow.js`
- `node app/test_page.cjs` tests the page with a stand-in for the model.
- `build.py` writes `ayat.json`: the text, unchanged, and its consonants and vowels.
- Browsers keep the runtime for a year, so its version is in its address. `node --test browser_check/test_runtime.js` names each file
  to change with it.

## Test Eqraa against Manar

Open http://localhost:8765/manar.html on the computer, with Manar on the phone. The page shows 24 ayat and what to do in each: 12 planned
mistakes, 4 tajweed rules left out, 8 correct. Both apps listen to the same recitation. The reciter first taps what Manar marked, and only then
sees what Eqraa marked. Eqraa's answer comes from the app itself, in a hidden frame. Of the 93 words, 12 are wrong, 6 carry a missing tajweed
rule, and the other 75 are right, so only a mark on those is a false alarm. If Manar gives no answer, that ayah is counted for neither app.
`node app/test_manar.cjs` tests the page with a stand-in for the model.

## Measure a phone

Open `/phone.html` on the phone and press the button. It loads the model and times it on made-up sound, for 10 seconds and for a
minute, and shows how long someone would wait after reciting. It uses no microphone and sends nothing. If the phone closes the page
because memory ran out, the next visit says at which step. `node app/test_phone.cjs` tests the page with a stand-in for the model.

## Known false marks

Any mistake marks the whole word, so one misheard letter turns a correct word red: 17 of 274 correct words in Moe's clips, 1 of 123 in
al-Qahtani's and 634 of 3,839 (17%) in QuranMB. It marks 1,073 of the 1,442 words that QuranMB's experts heard as wrong (74%).

Vowels, measured on Muaalem FastConformer: on correct vowels, another one was heard 0 of 704 times in our own clips and 361 of
14,178 times (2.5%) in QuranMB, so 206 of 753 fully correct QuranMB clips would get at least one wrong mark. Of the real vowel
mistakes in QuranMB, 183 of 276 (66%) were heard as another vowel. We accept these marks because a missed mistake is worse here.

## The tanween signs

Our text writes a sequential tanween as a tanween and a small meem, which only one font draws correctly. Ours had drawn a real meem,
the sign for iqlab. `fast_test/fonts/fix_tanween.py` adds the rule to our font. The text is unchanged.

While someone recites, `liveColours` in `index.html` gives the model 0.52 s of sound at a time and `live` in `follow.js` colours
the finished words. Green comes as soon as the whole word was heard. Red waits until the next words show where the reciter is.
At the end the rules read everything that was heard once more, and those marks are the ones that count. The model doesn't listen a second
time, unless live listening gave up because the device was too slow.

## Check with tajweed (an experiment, off by default)

`tajweed.py` lists the rules of every ayah from quran-transcript's sounds, `build.py` stores them, and `tajweed.js` compares them with
the signs that the model writes. The word stays green and gets a dotted line, because this is a note and not a mistake.

- Noted: qalqalah, ikhfa, iqlab, ikhfa shafawi, a clear noon where idgham is due, izhar, a short ghunnah on ن and م, a natural, muttasil
  or lazim madd that is too short, and the sakt of 83:14.
- Not noted: munfasil madd, the madd before a stop, and leen, because more than one length is correct; a madd that is too long; the
  length of the ghunnah on ي and و; heavy and light letters; and rules between two ayat.
- No joining rule is noted where the reciter was silent for 0.6 seconds between the two words.
- Our saved correct clips have no iqlab, ikhfa shafawi, lazim madd or sakt, so those are untested. The clips helped to choose the rules, so their
  counts don't prove them. A tajweed teacher has not checked any of this.

## Finding the place on a page (an experiment, not in the app yet)

`place.js` searches the page for the last 14 consonants heard, and `tracker` then colours from there with `live` and notices a jump.
It waits when two places fit almost equally well. `node --test app/test_place.js`

Measured without sound, with consonants made from the text and up to 1 in 10 changed at random: a random word on a page-sized piece
(421 consonants) was found after 6 consonants in the median, at the wrong place in 0.03% of 4,000 tries or fewer; in the whole Quran after
10, never at a wrong place in 150 tries per setting. Real mistakes are not random, so live recitation still has to be tested.
