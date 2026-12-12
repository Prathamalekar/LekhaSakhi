# LekhaSakhi · Bolti Bahi

A voice ledger for self-help group (SHG) meetings. Each member says her payment in Hindi or
Hinglish, the app reads it back, she says "haan", and only then is it saved. The three office
bearers open each meeting with their fingerprints, the treasurer's cash count closes it, and their
fingerprints seal it. Anyone can then tap **"Hisaab jaanchiye"** to prove the books are unchanged.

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

0. **Once:** tap **Demo samooh se try karein**, then **Sadasya → Padadhikari aur angootha**. Choose
   Sunita, Kamla and Rekha as Adhyaksh, Sachiv and Koshadhyaksh, and tap **Angootha jodiye** for
   each. This adds a passkey (Touch ID, Windows Hello, a phone, or Chrome's DevTools → WebAuthn
   virtual authenticator); one computer can hold all three for a demo.
1. **Nayi meeting shuru karein** (allow the mic). Three rings appear: each office bearer taps
   **Haan, angootha**. If only two came, they open it with a spoken reason ("do se khuli").
   Tap a few members, then **Aage**.
2. Tap **Sunita**. When the mic turns red, say **"सौ बचत, पाँच सौ किस्त"**.
3. The app reads back: *"सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?"*
   The amounts appear on a card marked "not saved yet".
4. Say **"हाँ"**. You hear *"दर्ज हो गया"* and her tile turns green. Her loan drops from ₹5,000
   to ₹4,550 (₹50 interest first, ₹450 principal).
5. Tap **Meena**, say **"बचत सौ, किस्त डेढ़ सौ"**, then **"नहीं"** → **"किस्त"** → **"सौ"**: the
   corrected amount is read back, and the old one stays in history as corrected.
6. Tap **Meeting band karein**. The app says the expected total; say the counted cash
   (for example **"आठ सौ पचास"**), type it, or use the note counter (₹500 … ₹10 and coins). It
   says *"हिसाब मिल गया"*, or asks why it differs; a spoken reason closes the meeting.
7. **Muhar lagaiye**: the seal reads back the day's totals and the three office bearers sign it.
8. **Ledger → Hisaab jaanchiye** re-checks every entry, seal and fingerprint and says
   *"हिसाब सही है"*. Ledger also shows balances, the journal (a wrong entry is reversed with two
   fingerprints) and a LokOS-style CSV. **Settings** edits the rules and starts over.
9. Back on **Home**, past meetings show their number, the cash check and the seal.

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
   the Hindi phrase file (`backend/app/voice/lang/hi/phrases.json`), so **every rupee in an answer comes from the ledger, not the model**.
5. **Browser text-to-speech** reads it aloud. Each answer shows "Rules · 0 tokens" or "Gemini · model".

## Books anyone can check

- **No single person moves money.** A loan, withdrawal, deposit or correction asked for by voice
  becomes a proposal: her own "haan" sends it to the office bearers, and it runs only after enough
  of them sign on their own passkeys (two; three for a loan of the bylaws' large-loan limit or more,
  ₹10,000 unless the group sets its own). Each signature covers the proposal's hash, so a signed
  request cannot be changed, and the count it was made with never changes. The requester and the
  member it is for cannot approve it. A "no" needs a reason, which the group hears. Changing office
  bearers and writing off a loan also need the group's resolution. Unsigned proposals expire (a job
  checks every five minutes). One office bearer can pause all money moves in an emergency; resuming
  takes two.
- **Double-entry books with a hash chain.** Every rupee is a journal entry whose debits equal its
  credits, numbered per group, each hashed with the one before it. Balances are always computed
  from the entries; nothing is edited, a mistake is reversed.
- **Opening quorum and seal.** A meeting opens when three office bearers sign (or two with a
  spoken reason), closes when the cash count matches or its difference is explained and no
  proposal waits, and is sealed by three signatures over its totals and the books' latest hash.
- **The bank, checked against the books.** A passbook photo (read by our own OCR server) or the
  bank's CSV statement becomes rows, each passbook row read back first. Reconciling matches them
  to the books by cheque or reference, then by amount within seven days, and builds the
  reconciliation statement; every bank row the books do not have, and any balance that differs,
  becomes a task for the treasurer. A member can pay by UPI to the SHG's account (only where the
  bank gives it a UPI address); the money counts after she hears it and says "haan".
- **LokOS workbooks.** `GET /api/lokos/cutoff.xlsx?on=<date>` gives the member cut-off sheet in the
  layout of the public SRLM sheet (savings by type, every running loan) and the SHG's balances;
  `/api/lokos/meetings/{id}.xlsx` gives one meeting in LokOS's menus (attendance, member and
  group transactions, bank, cash box, corrections); `/api/lokos/profiles.xlsx` the profile,
  members, bank accounts and office bearers. Every column's LokOS label is in
  `backend/app/integrations/lokos/mapping.yaml`. Account numbers leave masked and ID numbers
  not at all. Only the bookkeeper, CRP and office bearers may download them.
- **"Hisaab jaanchiye"** walks the whole chain, every seal and every stored signature again, and
  names the first entry or meeting that does not match.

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
repayment pays interest first, then principal (never below zero). A loan paid out through the
loans module has a schedule instead: a kisht pays overdue instalments first, then the interest
due, then principal, and anything more pays the next instalments ahead; unusual amounts (savings other
than ₹100, a repayment above loan + interest, not a multiple of ₹10) are asked about, never rejected.

## Speech engines

| Engine | Key | Status in this build |
|---|---|---|
| Browser speech recognition and voice (Chrome/Edge, `hi-IN`) | None | **Default, working** |
| Number keypad and Haan/Nahi buttons | None | **Working fallback** |
| Our own listening server (IndicConformer behind `POST <url>/transcribe`) | `SPEECH_SERVER_URL` | **Adapter built** (`/api/stt` tries it first); the server itself is not in this repo. Settings shows "not running" |
| Our own passbook reader (Tesseract with Hindi data, or PaddleOCR, behind `POST <url>/ocr`) | `OCR_SERVER_URL` | **Adapter built** (`/api/bank/accounts/{id}/passbook`); the server itself is not in this repo. Without it the photo is "not running"; text the phone read still works |
| Sarvam listening (saaras:v4), speaking (bulbul:v3, the "Sakhi" voice) and dictation | `SARVAM_API_KEY` | **Adapter built** (`/api/stt`, `/api/tts`, dictation fallback); fixed prompts cached in memory. Settings shows "key not set" |
| Wispr Flow, dictated notes only (never amounts) | `WISPR_API_KEY` | **Adapter built** (`/api/meetings/{id}/dictate`); needs 16 kHz mono WAV, otherwise Sarvam takes it |
| Gemini for messy payment sentences | `LLM_PROVIDER=gemini` + `GEMINI_API_KEY` | **Built, off by default.** Only when the rules fail; it may only label numbers our parser heard, never sees a balance, and the draft is read back for "haan" |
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
cd frontend && npm ci && npm test                                                              # turn, approvals, cash count, passkeys
```

To run the server outside Docker, start the same `dev-db`, then
`cd backend && DATABASE_URL=postgresql+psycopg://lekhasakhi@localhost:5433/lekhasakhi uvicorn app.main:app --reload`
(the server has no default database). It migrates the database on start (Alembic, `backend/migrations/`) and reads
`DATABASE_URL` and the keys from the environment, or from OpenBao when `OPENBAO_ADDR` is set.

CI runs both on every push, then builds the image, starts it with no keys and checks the health
endpoint and main screen: the fresh-clone test, automated.

## Known limits

- Voice needs Chrome or Edge; their Hindi recognition usually needs internet. The server's voice
  functions (`/api/stt`, `/api/tts`, `/api/meetings/{id}/dictate`, `expect: "intent"` and
  `"member"` in `/api/understand`) are API only: today's screens still use the browser's own voice.
  On-device listening (sherpa-onnx) and pre-recorded prompts come with the offline app. Bhashini is
  not built. Only Hindi has a language pack; the voice corpus (`backend/tests/fixtures/voice/hi/`)
  has no noisy recordings yet, and its 95% bar is ours until the group agrees one.
- One group. Signing is real (passkeys). Phones can bind a device key and sign in with tokens
  (`/api/devices`, `/api/sessions`), but the web screens do not sign in yet: without a token the
  local development user answers while `DEV_SIGN_IN` is on. It is off by default; `docker compose`
  turns it on for the local run, and the server refuses it on any site but `localhost`. Passkeys need
  `localhost` or HTTPS. Hindi and Hinglish only.
- Voice match, Play Integrity and the Aadhaar check are wired but have no provider yet: they say
  "not set". Voice match also needs `FIELD_ENCRYPTION_KEY`.
- Online only: offline meetings and sync come in a later stage.
- The new meeting functions (calendar, agenda and dues, turns by id, group transactions, practice
  meetings) are API endpoints (`/api/meetings/plan`, `/api/meetings/{id}/agenda`, `/api/turns/...`,
  `/api/meetings/{id}/group-transactions`, `/api/practice-meetings`); today's meeting screen still
  uses the older calls. Dues take each loan's instalment from its schedule; a loan from before the
  app (an opening balance) still owes only its interest each meeting.
- The registry has API endpoints (`/api/groups`, `/api/members/{id}/profile`, `/api/directory`,
  `/api/cutoff-sheets`, ...) but no screens yet beyond the consent step when adding a member.
- No LGD place list ships: load one with `python -m app.registry.locations < places.csv` (in Docker:
  `docker compose exec -T app python -m app.registry.locations < places.csv`).
- A member who leaves with a balance is marked "settlement pending"; her settlement
  (`POST /api/members/{id}/settlement`) is a proposal of two office bearers. A member photo is
  only a stored reference (no file storage yet).
- The ledger's books and statements, closed periods, the daily fingerprint, the share-out and the
  rebuild are API endpoints under `/api/ledger/...`, with no screens yet. Entries are dated by the
  day they were posted (India time).
- Loans are API endpoints under `/api/loans/...` and `/api/group-loans/...`, with no screens yet.
  Repayment capacity is not checked (there is no income diary yet); a cash credit records its
  first draw only; the subvention figure is an estimate.
- A repayment above loan + interest is flagged; if confirmed anyway, the extra is not recorded
  and will show up as a difference in the cash check.
- The CSV and the LokOS workbooks follow LokOS's public manuals and a state's public cut-off
  sheet; LokOS's data dictionary and upload format are not public. Labels marked `ours` in
  `mapping.yaml` are to be checked against the data dictionary once a state partner gives it.
  There is no LokOS API adapter (push, pull, nightly compare) until access is granted.
- Balance questions ("मेरा कितना जमा है?") are in the API but not yet on screen.

## Project layout

```
backend/   FastAPI + PostgreSQL: core/ (settings, ids, money, database, audit), identity/ (people,
           roles, passkeys, phones and sign-in, consent, PINs, voice match, Aadhaar check, recovery),
           registry/ (SHG, VO and CLF profiles, members, bylaws, bank accounts, LGD places, cut-off
           import), ledger/ (double-entry books, chain, seals, books and statements, periods,
           share-out, settlement), loans/ (requests, schedules, repayment, group loans),
           approvals/ (proposals and
           signatures), meetings/ (calendar, quorum, attendance, agenda and dues, turns, group
           transactions, cash count, close, seal, practice), trust/ (Hisaab jaanchiye),
           voice/ (listen, speak, dictate, language packs in lang/<code>/, parse/, read-back,
           llm_extract, provider adapters), integrations/lokos/ (field map and LokOS workbooks),
           routes/ (API), migrations/ (Alembic), tests/
frontend/  React + Vite + TypeScript + Tailwind: api/ (client, passkeys), flow/ (turn, approvals and
           cash-count machines), voice/, screens/, components/
docs/      PRODUCT_SPEC.md (the product and build plan), ARCHITECTURE.md (hackathon version),
           DEMO_SCRIPT.md, DECK_NOTES.md
```

Built during the hackathon with Claude Code.

## License

[MIT](LICENSE)
