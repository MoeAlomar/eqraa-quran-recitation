#!/usr/bin/env bash
# Put the app on a Linux server that has git, npm and Docker, such as InstaBox's agent-browser machine:
#   bash <(curl -fsSL https://raw.githubusercontent.com/MoeAlomar/eqraa-quran-recitation/main/app/host.sh)
# The server only hands out files. The model runs in the visitor's browser, and no recording is ever sent here.
# Run it again to update. It listens on port 8080; the server's own proxy must add https, or browsers refuse the microphone.
set -euo pipefail

CODE=${CODE:-$HOME/eqraa}
REPO=https://github.com/MoeAlomar/eqraa-quran-recitation.git
BRANCH=main
MODEL=https://huggingface.co/obadx/muaalem-fastconformer-base-v1/resolve/6fe7b3ad531f202e5e0f828277fa24b67d061e08
WEIGHTS=882353de75defb2fd9c28f671497da848ebd8bc0f124aa1639a09f489bca9677

if [ -d "$CODE/.git" ]; then
  # Works also when this branch was renamed or its history was rewritten. It stops if a file was changed here by hand.
  [ -z "$(git -C "$CODE" status --porcelain --untracked-files=no)" ] || { echo "Files were changed in $CODE. Nothing was updated."; exit 1; }
  git -C "$CODE" fetch --depth 1 origin "$BRANCH"
  git -C "$CODE" checkout -q -B "$BRANCH" FETCH_HEAD
else git clone --depth 1 --branch "$BRANCH" "$REPO" "$CODE"; fi
cd "$CODE"
(cd browser_check && npm ci --omit=dev --ignore-scripts --no-audit --no-fund)

mkdir -p models/muaalem-fastconformer-base-v1
(cd models/muaalem-fastconformer-base-v1
 for f in vocab.json LICENSE NOTICE fastconformer_streaming_processor_f32.tflite fastconformer_streaming_int8.tflite; do
   [ -s "$f" ] || { echo "Getting $f"; curl -fL --retry 3 -o "$f.part" "$MODEL/$f"; mv "$f.part" "$f"; }
 done
 echo "$WEIGHTS  fastconformer_streaming_int8.tflite" | sha256sum -c -)

D=docker; docker info >/dev/null 2>&1 || D="sudo docker"
$D rm -f eqraa-app >/dev/null 2>&1 || true
$D run -d --name eqraa-app --restart unless-stopped --read-only --tmpfs /config --tmpfs /data --cap-drop ALL \
  --cap-add NET_BIND_SERVICE --security-opt no-new-privileges -p 8080:8080 \
  -v "$PWD/app/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$PWD/app:/srv/app:ro" -v "$PWD/fast_test/fonts:/srv/fonts:ro" \
  -v "$PWD/browser_check/engine.js:/srv/engine.js:ro" -v "$PWD/swap_test/recorder.js:/srv/recorder.js:ro" \
  -v "$PWD/browser_check/node_modules/@litertjs:/srv/litertjs:ro" \
  -v "$PWD/models/muaalem-fastconformer-base-v1:/srv/model:ro" caddy:2 >/dev/null

for _ in $(seq 20); do curl -fsS -o /dev/null http://localhost:8080/ 2>/dev/null && break; sleep 1; done
for p in / phone.html ayat.json engine.js recorder.js follow.js tajweed.js model/vocab.json model/LICENSE node_modules/@litertjs/core/dist/index.js; do
  curl -fsS -o /dev/null "http://localhost:8080/${p#/}" || { echo "NOT READY: $p"; exit 1; }
done
echo "READY: the app is on port 8080"
