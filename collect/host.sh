#!/usr/bin/env bash
# Put the volunteers' recording page on a Linux server that has git and Docker and adds https by itself, such as InstaBox:
#   bash <(curl -fsSL https://raw.githubusercontent.com/MoeAlomar/eqraa-quran-recitation/main/collect/host.sh)
# It listens on port 8090. Run it again to update: the recordings stay.
#   bash ~/eqraa/collect/host.sh pack      puts all recordings in one file to download, recordings.tar
set -euo pipefail

CODE=${CODE:-$HOME/eqraa}
DATA=${DATA:-$HOME/eqraa-recordings}      # outside the code folder, and never in git
REPO=https://github.com/MoeAlomar/eqraa-quran-recitation.git
BRANCH=main

if [ "${1:-}" = pack ]; then
  (umask 077; tar -C "$DATA" --exclude='.part-*' -cf "$HOME/recordings.tar" .)
  echo "$(ls "$DATA/recordings" 2>/dev/null | wc -l) people's files are in $HOME/recordings.tar"
  echo "Download it, then delete it: rm ~/recordings.tar"
  exit
fi

if [ -d "$CODE/.git" ]; then
  # Works also when this branch was renamed or its history was rewritten. It stops if a file was changed here by hand.
  [ -z "$(git -C "$CODE" status --porcelain --untracked-files=no)" ] || { echo "Files were changed in $CODE. Nothing was updated."; exit 1; }
  git -C "$CODE" fetch --depth 1 origin "$BRANCH"
  git -C "$CODE" checkout -q -B "$BRANCH" FETCH_HEAD
else git clone --depth 1 --branch "$BRANCH" "$REPO" "$CODE"; fi
mkdir -p "$DATA"; chmod 700 "$DATA"

D=docker; docker info >/dev/null 2>&1 || D="sudo docker"
$D build -q -t eqraa-collect -f "$CODE/collect/Dockerfile" "$CODE" >/dev/null
$D rm -f eqraa-collect >/dev/null 2>&1 || true
# It runs as this user, so that the recordings can be downloaded from the Files tab.
# All visitors may seem to come from the proxy's one address, so the hourly limit is higher here.
$D run -d --name eqraa-collect --restart unless-stopped --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp --cap-drop ALL \
  --security-opt no-new-privileges --memory 400m -p 8090:8000 -v "$DATA:/data" \
  -e UPLOADS_PER_HOUR=200 -e MAX_ALL=10000000000 eqraa-collect >/dev/null

for _ in $(seq 20); do curl -fsS -o /dev/null http://localhost:8090/health 2>/dev/null && break; sleep 1; done
curl -fsS -o /dev/null http://localhost:8090/ || { echo "NOT READY"; $D logs --tail 20 eqraa-collect; exit 1; }
echo "READY: the recording page is on port 8090"
