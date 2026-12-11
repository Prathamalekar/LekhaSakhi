# Running Lekha Sakhi on the server (lekhasakhi.onera.in)

One Lightsail instance in Mumbai (ap-south-1, so data stays in India), Ubuntu, 2 GB memory.
Caddy serves HTTPS and passes requests to the app; the app and its database are not reachable
from outside.

## Once, in the Lightsail console

1. **Static IP** (Networking): attached to the instance; GoDaddy's A record `lekhasakhi` points to it.
2. **Firewall** (the instance, Networking, IPv4): allow **SSH 22, HTTP 80, HTTPS 443**. Never open
   8080 or 5432: started without this guide, the app runs in development sign-in mode, where
   anyone reaching it acts as an administrator.
3. **Snapshots** (the instance, Snapshots): turn on automatic daily snapshots.

## On the server

Open a terminal on it: the instance's **Connect using SSH** button in Lightsail.

If the app was already started some other way, stop it first in that folder:
`sudo docker compose down` (the data stays in its volume).

Then, to install, and again any time to update:

```bash
curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/Prathamalekar/LekhaSakhi/books-and-approvals/deploy/setup.sh | bash
```

It installs Docker, adds 2 GB of swap, gets the code into `~/LekhaSakhi`, makes `~/LekhaSakhi/.env`
once (a random database password and encryption key), builds, starts, and says whether
`https://lekhasakhi.onera.in` answers. The first build takes several minutes.

## Settings (`~/LekhaSakhi/.env`, on the server only)

Open it with `nano ~/LekhaSakhi/.env`, change, save (Ctrl+O, Enter, Ctrl+X), and run the script again.

- `ANDROID_CERT_FINGERPRINTS`: the Android app's signing certificate, SHA-256 (from
  `./gradlew signingReport` in `frontend/android`). The debug one now; the release one is added
  when there is a release key (A8). Without it, passkeys made in the app are refused.
- `SARVAM_API_KEY`, `GEMINI_API_KEY`: your own keys, typed on the server only. Empty, the app
  still starts and says "key not set".
- Everything else is in `.env.example` at the top of the repository.

## The first person

The server starts empty. Make the first CRP's enrolment code (a draft group with her as CRP):

```bash
cd ~/LekhaSakhi
sudo docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml exec app \
  python -m app.identity.enrolment --name "Her name" --group-name "The group's name"
```

She types the 8 digits on her phone within 15 minutes (section 6.1 of docs/ANDROID_APP.md).

## Checking

- `https://lekhasakhi.onera.in/api/health` answers `ok`.
- `https://lekhasakhi.onera.in/.well-known/assetlinks.json` names `in.onera.lekhasakhi` and the
  certificate (Android checks it before it makes a passkey).
- Logs: `sudo docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml logs -f app`
