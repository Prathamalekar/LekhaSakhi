#!/usr/bin/env bash
# One command on the server (Ubuntu or Debian on Lightsail), run again to update:
#
#   curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/Prathamalekar/LekhaSakhi/books-and-approvals/deploy/setup.sh | bash
#
# It installs Docker if missing, adds 2 GB of swap once, gets or updates the code in ~/LekhaSakhi,
# makes ~/LekhaSakhi/.env once with a random database password and encryption key (fill in your
# own API keys there by hand; never paste them anywhere else), then builds and starts the app
# behind HTTPS. Nothing secret is printed.
set -euo pipefail
BRANCH="${BRANCH:-books-and-approvals}"
REPO="${REPO:-https://github.com/Prathamalekar/LekhaSakhi.git}"
DIR="${DIR:-$HOME/LekhaSakhi}"
SITE="${SITE:-lekhasakhi.onera.in}"

say() { printf '\n== %s\n' "$*"; }

if ! command -v docker >/dev/null 2>&1; then
  say "Installing Docker"
  curl --proto '=https' --tlsv1.2 -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"

if ! swapon --show | grep -q /swapfile; then
  say "Adding 2 GB of swap (building the app needs more than 2 GB of memory for a moment)"
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

command -v git >/dev/null 2>&1 || { sudo apt-get update -qq && sudo apt-get install -y -qq git; }
if [[ -d "$DIR/.git" ]]; then
  say "Updating the code"
  git -C "$DIR" fetch -q origin "$BRANCH" && git -C "$DIR" checkout -q "$BRANCH" && git -C "$DIR" reset -q --hard "origin/$BRANCH"
else
  say "Getting the code"
  git clone -q -b "$BRANCH" "$REPO" "$DIR"
fi
cd "$DIR"

if [[ ! -f .env ]]; then
  say "Making .env (once): a random database password and encryption key"
  rand() { python3 -c "import secrets,base64;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"; }
  umask 077
  cat > .env <<ENV
# The server's own settings. Never commit or share this file.
SITE=$SITE
POSTGRES_PASSWORD=$(rand)
FIELD_ENCRYPTION_KEY=$(python3 -c "import secrets,base64;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())")
WEBAUTHN_RP_ID=$SITE
WEBAUTHN_ORIGINS=https://$SITE
APP_ORIGINS=https://localhost
ANDROID_PACKAGE=in.onera.lekhasakhi
# The Android app's signing certificate(s), SHA-256, comma-separated (debug now, release later)
ANDROID_CERT_FINGERPRINTS=
DEV_SIGN_IN=false
SEED_ON_START=false
# Your own keys: fill in on this server only (nano .env), then run this script again.
SARVAM_API_KEY=
GEMINI_API_KEY=
ENV
fi

say "Building and starting (the first build takes several minutes)"
$DOCKER compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
$DOCKER image prune -f >/dev/null

say "Status"
$DOCKER compose -f docker-compose.yml -f deploy/docker-compose.prod.yml ps --format 'table {{.Service}}\t{{.Status}}'
for i in $(seq 1 30); do
  if curl --proto '=https' --tlsv1.2 -fsS -m 5 "https://$SITE/api/health" >/dev/null 2>&1; then echo "https://$SITE is up."; exit 0; fi
  sleep 5
done
echo "The app runs, but https://$SITE does not answer yet: check that the Lightsail firewall allows"
echo "HTTP (80) and HTTPS (443), and that the domain points to this server's static IP."
