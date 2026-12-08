# LekhaSakhi · Bolti Bahi

A voice ledger for self-help group (SHG) meetings. Each member says her payment in Hindi or
Hinglish, the app reads it back, she says "haan", and only then is it saved. The meeting ends
with a cash check against what the treasurer counted.

## Run it (one command, no keys)

You need **[Docker Desktop](https://www.docker.com/products/docker-desktop/)** (running),
**[Git](https://git-scm.com/downloads)** and **Google Chrome**. Then:

```bash
git clone https://github.com/Prathamalekar/LekhaSakhi.git
cd LekhaSakhi
docker compose up --build
```

The first build takes a few minutes. Then open **http://localhost:8080** in **Google Chrome or
Microsoft Edge**. Nothing else is needed: no `.env`, no API keys, no downloads.

The app starts empty: create your group (name, savings per meeting, interest rate), add its
members with their opening savings and loan, and start a meeting. To look around first, tap
**"Demo samooh se try karein"** to load an invented group of ten members. (Set
`SEED_ON_START=true` to load that demo group automatically on an empty database.)

| Need | How |
|---|---|
| Port 8080 is busy | `APP_PORT=8090 docker compose up --build` and open http://localhost:8090 |
| Start fresh | Settings → "Sab mitaakar shuru karein", or `docker compose down -v` and run it again |
| Stop | `docker compose down` |

**Browser and mic:** voice works in Chrome and Edge. The mic only works on a secure page:
`http://localhost` is fine, but `http://<laptop-ip>:8080` on a phone is not (use an HTTPS tunnel
for phone tests). **No mic, or another browser?** Every step also works by tapping: Haan/Nahi
buttons, a number keypad, and a clearly labelled "Bina mic ke try karein (demo)" helper that
sends a typed or sample sentence through the same flow.

## 60-second demo

1. Tap **Demo samooh se try karein**, then **Nayi meeting shuru karein** and allow the mic.
   Tap a few members, then **Aage**.
2. Tap **Sunita**. When the mic turns red, say **"सौ बचत, पाँच सौ किस्त"**.
3. The app reads back: *"सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?"*
   The amounts appear on a card marked "not saved yet".
4. Say **"हाँ"**. You hear *"दर्ज हो गया"* and her tile turns green. Her loan drops from ₹5,000
   to ₹4,550 (₹50 interest first, ₹450 principal).
5. Tap **Meena**, say **"बचत सौ, किस्त डेढ़ सौ"**, then **"नहीं"** → **"किस्त"** → **"सौ"**: the
   corrected amount is read back, and the old one stays in history as corrected.
6. Tap **Meeting band karein**. The app says the expected total; say the counted cash
   (for example **"आठ सौ पचास"**). It says *"हिसाब मिल गया"* or tells you the difference.
7. **Ledger** shows balances and downloads a LokOS-style CSV. **Sadasya** adds members.
   **Settings** edits the group's rules, shows which engines are on, and starts over.
8. Back on **Home**, past meetings show whether the cash matched. **Nayi meeting** closes an open
   meeting and starts a fresh one.

## Meeting notes (Gemini drafts, the group approves by voice)

Many members can't read the register, so the meeting also ends with **minutes read aloud in Hindi**.

1. During the meeting, **"बातचीत रिकॉर्ड करें"** on the member grid records open discussion as text
   (a red banner shows whenever it is listening; tap a tile to tag who is speaking). Payment turns
   are kept as text too. Audio is never stored.
2. After the cash check the app asks **"आज की कोई और बात?"** and listens for up to a minute.
3. **"Baithak ke notes banaiye"**: Gemini turns the discussion into decisions, loan requests,
   issues, action items and the next meeting, each pointing to the lines it came from.
   Our code checks every item (real names, amounts actually said, sensible dates, no payments)
   and fills in attendance and money **from the ledger only**: Gemini never writes a rupee.
4. The app reads each section aloud; the group says **"हाँ"**, or "नहीं" → item number →
   "हटा दो" / "सही करो" and says the right words. Nothing is approved until the final "हाँ".
   Approved notes export as Markdown or JSON (Home → past meeting → Notes).

**No key needed:** without `GEMINI_API_KEY` (or if Gemini fails or times out) the app builds
template notes from the ledger, attendance and every discussion line, and they go through the same
read-back. To use Gemini, put `GEMINI_API_KEY=...` in a `.env` file next to `docker-compose.yml`
(never commit it) and restart. `GEMINI_MODEL` defaults to `gemini-3.8-flash`; if Google reports it overloaded (503) or rate-limited, `GEMINI_FALLBACK_MODEL` (`gemini-3.5-flash-lite`) is tried before template notes.
**Privacy:** use a free-tier Gemini key only with invented demo data. Google may use free-tier
content to improve its products; real SHG meetings need a paid-tier key. Only discussion lines,
member names, the group name and the date are sent, never audio, balances or payments.
Full design: [docs/NOTES_ARCHITECTURE.md](docs/NOTES_ARCHITECTURE.md).

## Ask LekhaSakhi (voice assistant)

The violet **LekhaSakhi** button (bottom right) answers spoken or typed questions in Hindi:
"सुनीता का कितना जमा है?", "मीना का लोन कितना बाकी है?", "आज कितना जमा हुआ?",
"किसने अभी नहीं दिया?", "अगली बैठक कब है?", "आज क्या फ़ैसले हुए?", and follow-ups like
"और उसका लोन?". Names work across scripts and spellings: a member typed as "anita" is found from
spoken "अनिता", and a misheard "संगीतइता" still means Sangeeta.

It is a standard cascaded voice agent, built to spend as few tokens as possible:

1. **Browser speech-to-text** (free) → the question and Chrome's alternative guesses.
2. **Rules first (0 tokens):** common questions are answered by our own code instantly, with no key.
3. **Gemini only for the rest:** one forced function call. Gemini sees just the question and the
   member names, and returns a tool name plus a member name (a few output tokens). It never sees a
   balance. An overloaded model is skipped for two minutes, so the fallback answers in about a second.
4. **Our code runs the tool** (read-only: ledger, attendance, notes) and writes the Hindi answer from
   `phrases_hi.json`, so **every rupee in an answer comes from the ledger, not the model**.
5. **Browser text-to-speech** reads it aloud. Each answer shows "Rules · 0 tokens" or "Gemini · model".

## How it works

The browser listens and speaks (Web Speech API, `hi-IN`). The server understands the sentence
and does the money. They talk over a small JSON API under `/api` (interactive docs at
http://localhost:8080/docs).

- **Starts with no keys.** The default path uses only free browser speech and our own
  rule-based understanding.
- **AI never touches money.** Speech becomes text; our own Python code turns text into amounts
  (Devanagari, Roman Hinglish, digits, English, and डेढ़/ढाई/साढ़े/सवा/पौने) and does every
  calculation in whole rupees. Money columns refuse fractional or negative rupees before
  anything reaches the database.
- **Nothing is saved until she says "haan".** Every entry is pending first. A correction keeps
  the old value in an append-only history (the database refuses edits to it).
- **Listen or speak, never both.** The mic is closed while the app talks, so it never hears itself.
- **A turn never blocks the meeting.** Silence or noise asks again; two noisy tries open the
  keypad; after three failed tries the tile turns yellow and the bookkeeper moves on.

Money rules: interest is 1% a month of the outstanding loan, rounded to the nearest rupee; a
repayment pays interest first, then principal (never below zero); unusual amounts (savings other
than ₹100, a repayment above loan + interest, not a multiple of ₹10) are asked about, never rejected.

## Speech engines

| Engine | Key | Status in this build |
|---|---|---|
| Browser speech recognition and voice (Chrome/Edge, `hi-IN`) | None | **Default, working** |
| Number keypad and Haan/Nahi buttons | None | **Working fallback** |
| Sarvam speech-to-text / text-to-speech | `SARVAM_API_KEY` | Slot ready, adapter not built; Settings shows "key not set" |
| Vosk offline (`--profile offline`) | None | Slot ready, not built; Settings shows "not running" |
| AI helper for unclear sentences | `ANTHROPIC_API_KEY` | Slot ready, not built; it would only suggest amounts, still read back for "haan" |
| Gemini meeting-notes drafting | `GEMINI_API_KEY` | **Working**; without a key, template notes. Settings shows "key not set" / "key rejected" |

All variables are optional; see [.env.example](.env.example). Keys stay on the server and are
never sent to the browser or returned by `/api/config`.

## Privacy and data

- **Audio is not stored**, only transcripts. Note that browser speech recognition may send audio
  to the browser maker's speech service (Google for Chrome, Microsoft for Edge).
- **The demo data is invented.** "Jai Maa Durga SHG" and its ten members are not real people.
- Discussion is saved as text only, after a spoken notice at the start of each meeting.
- Data lives in PostgreSQL, in the `lekhasakhi-db` Docker volume. Every request sees only the
  rows of its own groups (row-level security), and every write leaves an audit row.

## Tests and local development

The backend needs PostgreSQL. Docker Compose starts a local one on `127.0.0.1:5433`:

```bash
docker compose --profile dev up -d dev-db        # once; the tests make their own lekhasakhi_test database
cd backend && pip install -r requirements.txt -r requirements-dev.txt && python -m pytest -q   # parser, ledger, API, core
cd frontend && npm ci && npm test                                                              # turn flow state machine
```

To run the server outside Docker, start the same `dev-db`, then `cd backend && uvicorn app.main:app
--reload`. It migrates the database on start (Alembic, `backend/migrations/`) and reads
`DATABASE_URL` and the keys from the environment, or from OpenBao when `OPENBAO_ADDR` is set.

CI runs both on every push, then builds the image, starts it with no keys and checks the health
endpoint and main screen: the fresh-clone test, automated.

## Known limits

- Voice needs Chrome or Edge; their Hindi recognition usually needs internet.
- One group, one device. Sign-in is a local development user until passkeys arrive. Hindi and
  Hinglish only.
- A repayment above loan + interest is flagged; if confirmed anyway, the extra is not recorded
  and will show up as a difference in the cash check.
- The CSV is "LokOS-style": LokOS's real import format is not confirmed.
- Balance questions ("मेरा कितना जमा है?") are in the API but not yet on screen.

## Project layout

```
backend/   FastAPI + PostgreSQL: core/ (settings, ids, money, database, audit), identity/ (sign-in),
           language/ (understanding), ledger/ (money), routes/ (API), migrations/ (Alembic), tests/
frontend/  React + Vite + TypeScript + Tailwind: flow/ (turn state machine), voice/, screens/
docs/      PRODUCT_SPEC.md (the product and build plan), ARCHITECTURE.md (hackathon version),
           DEMO_SCRIPT.md, DECK_NOTES.md
```

Built during the hackathon with Claude Code.

## License

[MIT](LICENSE)
