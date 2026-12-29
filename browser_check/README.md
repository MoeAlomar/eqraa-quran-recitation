# Browser check

**Question:** can the 120 MB model run inside a web page, with the same result as in Python, and with the voice never leaving the page?

```
WAV file -> spectrogram -> model -> scores -> sounds heard
            (all inside the browser, WebAssembly, no server)
```

This is a technical check, not the app. It judges nothing.

## Run it

Get the model with the command at the top of `fast_test/run_fastconformer.py`. Then, with Node.js installed:

```
cd browser_check
npm install
cd ..
python browser_check/serve.py
```

Open http://localhost:8765 and pick some recordings. Add `?threads=4` to use four threads.

- `engine.js` cuts the sound into pieces, runs the model and reads its output.
- `serve.py` hands out files on this computer only. It can't receive any.
- `measure.js` measures it in Edge. `compare_scores.py` compares its scores with Python's.
- `test_recorder.js` uses the volunteers' recording page once, with a fake microphone.

## How the voice stays private

After the model has loaded, the page adds a rule that makes the browser refuse every request. `measure.js` counts requests after loading, and tries to send something in four ways to check that each is refused.

## Results, 29 December 2026

Edge 159, AMD Ryzen 5 7500F, 40 clips, median of 5 rounds. **No phone was measured.**

| | 1 thread | 2 threads | 4 threads |
|---|---|---|---|
| Computing per second of audio | 129 ms | 119 ms | 77 ms |
| Downloaded, first visit | 132.9 MB | 133.0 MB | 133.0 MB |
| Downloaded, second visit | almost nothing | almost nothing | almost nothing |
| Ready, first visit (files on the same computer) | 1.1 s | 1.1 s | 1.0 s |
| Ready, second visit | 0.9 s | 0.9 s | 0.8 s |
| Peak memory of the page | 542 MB | 588 MB | 588 MB |

Against Python on 80 clips (1,244 sounds): way 1 gave the same verdict every time, and way 2 differed on 5. The scores differ in a few 40 ms slices, mostly where one sound turns into the next. Python differs from itself about as much when its fast maths library is switched off, so this comes from rounding in the compressed model.

Several threads need two headers from the web server (see `serve.py`). GitHub Pages can't send them by itself.

## Licences

The model is [muaalem-fastconformer-base-v1](https://huggingface.co/obadx/muaalem-fastconformer-base-v1) by obadx, under the Quran Muaalem License 1.1: Apache-2.0 plus extra conditions, such as the notice at the top of the page and no ads. It isn't stored here. The runtime is LiteRT.js, Apache-2.0. The code here is our own and copies nothing from the author's demo.
