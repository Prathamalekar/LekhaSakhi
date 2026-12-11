#!/usr/bin/env bash
# Set one setting in the server's ~/LekhaSakhi/.env without it showing on screen or in the shell's
# history, then restart the app so it takes effect:
#
#   bash ~/LekhaSakhi/deploy/set-key.sh GOOGLE_VISION_API_KEY
#
# It asks for the value (hidden), replaces the line if it is there or adds it, and prints only
# whether a value is now set, never the value.
set -euo pipefail
NAME="${1:-}"
DIR="${DIR:-$HOME/LekhaSakhi}"
if [[ ! "$NAME" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
  echo "Usage: bash deploy/set-key.sh SETTING_NAME   (capital letters, digits and _ only)"; exit 1
fi
cd "$DIR"
[[ -f .env ]] || { echo "No .env in $DIR: run deploy/setup.sh first."; exit 1; }
read -rsp "Paste the value for $NAME, then press Enter: " VALUE; echo
[[ -n "$VALUE" ]] || { echo "Nothing pasted: $NAME left as it was."; exit 1; }
[[ "$VALUE" != *$'\n'* ]] || { echo "The value has a line break: not saved."; exit 1; }
umask 077
grep -v "^${NAME}=" .env > .env.new || true
printf '%s=%s\n' "$NAME" "$VALUE" >> .env.new
mv .env.new .env
unset VALUE
echo "$NAME is set. Restarting the app..."
docker info >/dev/null 2>&1 && DOCKER="docker" || DOCKER="sudo docker"
$DOCKER compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d >/dev/null 2>&1
echo "Done. Check: $DOCKER compose -f docker-compose.yml -f deploy/docker-compose.prod.yml logs app | grep Providers | tail -1"
