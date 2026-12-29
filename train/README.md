# Training the 120 MB model

**Question:** can a short training run make the model surer of fast recitation and imperfect microphones, without more false alarms and without hiding mistakes?

```
untouched model -> measure on voices it won't train on
      |
      v
train on ~2,900 clips, changed a little each time (faster, noisier, quieter)
      |
      v
measure again -> keep the best version only if it beats the untouched one
```

This is **fine-tuning**: we start from a model that already knows Quran sounds and adjust it in small steps. It uses the full-precision model (441 MB). The 120 MB file is a compressed copy, made after training.

## How to run it

Needs an NVIDIA GPU and Linux or WSL2. From the repo folder:

```
python3 -m venv .venv-train && . .venv-train/bin/activate
pip install -r train/requirements.txt
hf download obadx/muaalem-fastconformer-base-v1 config.json vocab.json processor_config.json tokenizer_config.json added_tokens.json model.safetensors LICENSE NOTICE --revision 6fe7b3ad531f202e5e0f828277fa24b67d061e08 --local-dir models/muaalem-fastconformer-base-v1
python train/test_train.py
python train/prepare.py data/small
python train/train.py data/small runs/check --minutes 5 --dev-limit 20
python train/train.py data/small runs/first
```

The test should end with `OK`. The check shows whether it fits in the GPU's memory. Then the real run prints a table at step 0 and every 250 steps.

## Data

| Set | What | Used for |
|---|---|---|
| train | [muaalem-annotated-v3](https://huggingface.co/datasets/obadx/muaalem-annotated-v3) (MIT), 150 clips per reciter | learning |
| dev | the same dataset, 3 other reciters | comparing, at normal speed and 1.3x |
| qdat | [qdat_bench](https://huggingface.co/datasets/obadx/qdat_bench) (Apache-2.0), 159 learners, ayah 5:109 | comparing |
| ours | `fast_test` and `swap_test` clips | the final check only, never for choosing |

No ayah from our tests, nor 5:109, is trained on from any voice.

## Why it is built this way

- **Small steps (learning rate 0.00002).** Large ones make a model forget what it knew.
- **Changed copies of each clip.** The label stays right because the sounds are the same. A clip is never made so fast that CTC has too few rows for its sounds.
- **Whole Quran, not only Juz Amma.** Seeing few ayat again and again teaches a model to recite from memory, and then it hides mistakes.
- **Swapped expectations.** A model that says "correct" to everything has no false alarms. So we also pretend that a ض, ظ, ص or س should have been its partner, and count how often the checker objects. No audio or ayah text is changed.
- **The best version is picked by a rule set before the first run** (`goal` and `still_strict` in `train.py`). False alarms weigh 10 times more than unsure sounds. A version that catches over 3% fewer swaps is refused.

## Limits

- The model's author already trained it on this dataset, so the dev reciters are not new voices to the model. The learners in qdat are the fairer check, but they read a single ayah.
- Professional reciters say ض and ظ correctly. This data can't teach the model how a wrong ض sounds. That needs recordings checked by someone qualified.
- 1.3x is a computer's speed-up, not a person reciting fast.
- The trained model stays under Muaalem's licence, QML.

## First run (2026-12-29): no gain on real recordings

2,850 training clips (7.1 hours, 19 reciters), 1,500 steps, 10.7 minutes on an RTX 4070 Super. "Unsure" sounds with way 2:

| Recordings | Untouched | Trained |
|---|---|---|
| One ordinary reciter, normal speed | 21 of 432 | 22 of 432 |
| The same reciter, fast | 21 of 432 | 22 of 432 |
| Learners (qdat) | 194 of 3,268 | 188 of 3,268 |
| Dev reciters, normal speed | 2 of 2,739 | 3 of 2,739 |
| Dev reciters, 1.3x by computer | 438 of 2,739 | 193 of 2,739 |

Swapped letters caught in our test: 11 of 20 with both. So the model learned the computer's speed-up, and that did not carry over to a person reciting fast. We keep the untouched model. More of the same data is unlikely to help; ordinary voices with checked labels are the next thing to try.

## Second run (2026-12-29): learning rate 10 times higher

The same data, seed and steps, with 0.0002 instead of 0.00002. Final version of each run:

| | Untouched | 0.00002 | 0.0002 |
|---|---|---|---|
| Training loss, last 250 steps | – | 0.049 | 0.030 |
| Goal (lower is better) | 0.1083 | 0.0685 | 0.0661 |
| Dev reciters, 1.3x: wrong sounds, of 6,932 | 305 | 101 | 85 |
| Ordinary reciter, normal: unsure, of 432 | 21 | 22 | 29 |
| Ordinary reciter, fast: unsure, of 432 | 21 | 22 | 34 |
| Ordinary reciter, normal: flagged by way 1, of 432 | 6 | 7 | 11 |
| Ordinary reciter, fast: flagged by way 1, of 432 | 11 | 11 | 14 |

Way 2 flagged one sound at each speed with all three. Swaps caught (way 2): 11, 11 and 10 of 20. The higher rate fits our training material better and the real voice worse. One voice and one run per rate, so this is a hint, not proof.
