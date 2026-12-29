# The app, first version

Pick ayat from the last thirtieth of the Quran, recite them, and see which words and letters the model heard differently.
Everything runs inside the page: after loading, the browser refuses every request the page might make.

```
microphone -> Muaalem FastConformer -> consonants heard -> rules of word_test/follow.py -> marks
```

- **Red word:** forgotten or wrong. **"كلمة زائدة":** an added word. **Red underlined letter:** another consonant was heard,
  or none (transcribe and compare). GOP isn't in the page yet.
- Repeats, restarts and starting at the third word or later aren't mistakes. Grey words were skipped by a late start.
- Whatever comes before the first word isn't marked, because it may be the isti'adha or the basmala.

**It doesn't check** vowels, madd or other tajweed rules, and it will make mistakes. It isn't a replacement for a teacher.
Reciting two ayat in one breath changes the end of the first one, so a letter there may be marked wrongly.

## Run it

Get the model with the command at the top of `fast_test/run_fastconformer.py`, and run `npm install` in `browser_check`.
Then `python app/serve.py` opens it at http://localhost:8765, on this computer only.
On Windows you can double-click `app\start.cmd`.

## Put it online

`app/host.sh` gets the app and the model on a Linux server and serves them on port 8080 (`app/Caddyfile`). The command is at its top.
The server only hands out files; recordings never reach it. A first visit downloads about 133 MB.

- `follow.js`: the rules, checked against the Python ones with `cases.json` (made-up sounds). `node --test app/test_follow.js`
- `build.py` writes `ayat.json`: the text, unchanged, and its consonants.
