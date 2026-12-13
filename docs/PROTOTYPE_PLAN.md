# Prototype plan: hosted services now, our own later

Since 11 December 2026 Lekha Sakhi is being finished as a **working prototype**: every feature
works end to end, using hosted services (APIs with keys) wherever building our own would take
weeks. Each service sits behind one function in the server, so moving to our own server later
changes that function, not the features.

Two people work in parallel:

- **You** create the accounts, put their keys on the server, and prepare test material and
  scheme facts (sections 2 and 3).
- **Claude** builds the app and the server code, connects each key as it arrives, and checks
  it end to end on the phone (section 5).

What stays as it is: the six rules in CLAUDE.md. Above all, no hosted service decides or writes
money. Every amount a service reads (a passbook photo, a spoken sentence) is read back to her,
and counts only after her "haan".

Before a real pilot with real groups, each hosted service is replaced by one in India
(rule 6). Section 6 lists the contracts for that.

## 1. What runs where

| Feature | Prototype | Later (our own) | Setting on the server |
| --- | --- | --- | --- |
| Listening (speech to text) | Sarvam | Our speech server | `SARVAM_API_KEY`, `STT_PROVIDER=sarvam` (set) |
| Speaking (the Sakhi voice) | Sarvam | Same, or the phone's own voice | `TTS_PROVIDER=sarvam` (set) |
| Notes, Ask Sakhi, messy sentences | Gemini | Same, or an India-hosted model | `GEMINI_API_KEY`, `LLM_PROVIDER=gemini` (set) |
| Her voice home: which screen her sentence asks for | **Gemini** (the sentence only; a place comes back, never an amount) | Same, or an India-hosted model | `GEMINI_API_KEY` (no `LLM_PROVIDER` needed) |
| Ask Sakhi: answers from the app's own tools, opens screens, drafts for her "haan" | **Gemini** with function calling (sees what the tools return for this person: her group's names and numbers) | An India-hosted model: names with amounts must not leave India for a real pilot (rule 6) | `GEMINI_API_KEY` |
| The same with no internet | **Multilingual MiniLM on the phone** (ONNX Runtime; 135 MB from Hugging Face at a pinned revision, each file's SHA-256 checked, downloaded once when she taps it), after keyword rules | The files from our own server in India | none |
| Passbook photo to text (OCR) | **Google Cloud Vision** | Our OCR server | `GOOGLE_VISION_API_KEY` |
| Listening with no internet | **Android's own speech recognition** (Hindi pack on the phone) | Sherpa with our Hindi model | none |
| WhatsApp receipts and reminders | **Twilio WhatsApp sandbox** | An approved WhatsApp provider | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` |
| Balance by phone call | **Twilio Voice** (calls her) | An Indian telephony provider | the same two, plus `TWILIO_CALL_FROM` |
| UPI payment that confirms itself | **Razorpay test mode** | The bank's own collect | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` |
| More languages | **Sarvam translation** and voices, checked by a speaker | Same | `SARVAM_API_KEY` |
| Voice match, Aadhaar check, Play Integrity, public fingerprint log, SMS | Left out of the prototype | Later | none |

The server reports each service as `ready` or `key not set`, never the key. Check with:

```bash
cd ~/LekhaSakhi && sudo docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml logs app | grep Providers | tail -1
```

The phone app shows the same report under Settings, once you are signed in.

## 2. Your accounts and keys

### How to put any key on the server

Once, after Claude pushes new code, update the server so it knows the new settings:

```bash
curl --proto '=https' --tlsv1.2 -fsSL https://raw.githubusercontent.com/Prathamalekar/LekhaSakhi/books-and-approvals/deploy/setup.sh | bash
```

Then, for each key, run this with the setting's name. It asks for the value without showing it,
saves it in `~/LekhaSakhi/.env`, and restarts the app:

```bash
bash ~/LekhaSakhi/deploy/set-key.sh GOOGLE_VISION_API_KEY
```

For a demonstration with one phone, one office bearer's thumb can open a meeting:
`bash ~/LekhaSakhi/deploy/set-key.sh MEETING_OPEN_SIGNATURES` and answer `1`. Answer `3` (the rules)
before a real pilot. Money and the seal keep their full number of signatures either way.

Never paste a key into a chat, a document or a commit. If one leaks, delete it in its
dashboard and make a new one.

### 2.1 Google Cloud Vision (passbook photos), first

1. Open console.cloud.google.com and create a project, for example `lekhasakhi-prototype`.
2. **Billing**: link a billing account. Vision has a free monthly allowance, and a few hundred
   photos cost little.
3. **APIs & Services, Library**: search "Cloud Vision API" and press **Enable**.
4. **APIs & Services, Credentials**: **Create credentials, API key**. Then **Edit API key,
   API restrictions, Restrict key** and tick only **Cloud Vision API**. Save.
5. On the server: `bash ~/LekhaSakhi/deploy/set-key.sh GOOGLE_VISION_API_KEY`
6. Check: the Providers line shows `'ocr': {... 'active': 'google_vision'`.

### 2.2 Sarvam (more credits)

Add credits in Sarvam's dashboard. Listening, speaking, dictation and translation all use the
key that is already set. Set a usage alert there if it offers one.

### 2.3 Twilio (WhatsApp and calls)

1. Sign up at twilio.com (a trial account is enough).
2. **WhatsApp sandbox**: Console, Messaging, Try it out, **Send a WhatsApp message**. From your
   phone's WhatsApp, send the join code it shows (for example `join <two-words>`) to the
   sandbox number. Each tester's phone must do this once.
3. **Your number for calls**: Phone Numbers, Verified Caller IDs: add your own mobile (a trial
   calls only verified numbers). Then get a Twilio phone number (Phone Numbers, Buy a number;
   the trial gives one free).
4. On the server, one at a time:
   - `TWILIO_ACCOUNT_SID` (starts with `AC`, on the console's front page)
   - `TWILIO_AUTH_TOKEN` (same page, "Auth Token")
   - `TWILIO_WHATSAPP_FROM`: `whatsapp:` followed by the sandbox number, for example `whatsapp:+14155238886`
   - `TWILIO_CALL_FROM`: your Twilio number, for example `+1...`
   - `PUBLIC_URL`: the server's own address, for example `https://lekhasakhi.onera.in`. Twilio
     fetches a voice note's audio from it (voice notes also need `SARVAM_API_KEY`)
5. **Try it**: in Sadasya, tap a member's WhatsApp button, type her mobile (the phone that
   joined the sandbox) and tick her "haan". Her next confirmed turn sends a receipt within a
   minute (the worker's `send_messages` job); "Call karke bataiye" on her own phone rings her
   with her balance. `GET /api/v1/messages` lists each message's status (`sent`, `failed` with
   its reason, `not_set` when a key is missing), never its words.

How it works (`backend/app/notify/`): a receipt is queued in the same transaction as her
"haan" (so a synced turn queues it too, once), reminders are queued hourly at her chosen hour
(09:00 India time unless she changed it) for tomorrow's planned meeting or an instalment due
tomorrow, one per need, and the worker sends them; nothing goes between 21:00 and 08:00. She
chooses a written message, a voice note or none, and her language, by voice (`set_preferences`).
A voice note is the same message as WhatsApp audio: Twilio fetches it from `PUBLIC_URL` with a
one-off token, and it is spoken from the books in her language when fetched, never stored. The
words are built from the books when sent; the queue holds only ids. The sandbox sends free text only to numbers that joined
it; a real pilot needs an approved WhatsApp sender and message templates, and an Indian
telephony provider for calls (rule 6).

### 2.4 Razorpay (UPI, test mode)

1. Sign up at razorpay.com. Stay in **Test mode** (the toggle at the top): no KYC is needed and
   no real money moves.
2. **Account & Settings, API Keys**: **Generate test key**. You get a Key Id (`rzp_test_...`)
   and a Key Secret.
3. **Webhooks**: add `https://lekhasakhi.onera.in/api/v1/upi/razorpay` (Claude makes this route;
   add it when Claude says it is ready), event `payment_link.paid`, with a secret you make up.
4. On the server: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`.

### 2.5 The server itself (done)

`lekhasakhi.onera.in` runs behind HTTPS, daily snapshots are on, and the Android app's
fingerprint is set. If you add more servers (section 6), keep each one's firewall open only to
the main server's IP, `52.66.156.218`.

## 3. Test material and facts you can prepare

Keep personal data out of git. The folders under `samples/` are ignored by git; share their
contents with Claude on this Mac (copy them into the folder), never in the repository.

### 3.1 Hindi meeting recordings: `samples/voice/hi/`

Claude needs these to measure listening on the phone (with no internet) and to tune it.

- 50 to 100 short clips, each one sentence a member would say in her turn, such as
  "सौ रुपये बचत और दो सौ किश्त", "पचास जुर्माना", "हाँ", "नहीं, तीन सौ".
- Different voices if you can (several women, a noisy room, a quiet one).
- Format: WAV, 16 kHz, mono, `001.wav`, `002.wav`, and so on. The phone's Recorder app saves
  m4a; Claude can convert it, so m4a is fine too.
- One file `samples/voice/hi/transcripts.tsv`, one line per clip, three columns separated by a
  tab: the file name, the exact words spoken (in Devanagari), and the amounts as
  `savings=100;repayment=200` using these names: `savings`, `repayment`, `fine`, `voluntary`,
  `other`; or `yes` or `no` for an answer.

```
001.wav	सौ रुपये बचत और दो सौ किश्त	savings=100;repayment=200
002.wav	हाँ	yes
```

### 3.2 Passbook photos: `samples/passbooks/`

10 to 20 photos of passbook pages from two or three banks, taken with a phone as a bookkeeper
would (some straight, some at an angle, some in dim light). Cover or blur the account number
and names before copying them here. Name them `<bank>-<n>.jpg`, for example `sbi-1.jpg`.

### 3.3 Scheme facts: `backend/app/planner/schemes/` (these go in git)

The planner tells a member which schemes she may join. Every fact needs an official source, and
a person (you) checks each file once. One YAML file per scheme, named by its id:

```yaml
# backend/app/planner/schemes/pmjjby.yaml
id: pmjjby
name: Pradhan Mantri Jeevan Jyoti Bima Yojana
name_hi: प्रधानमंत्री जीवन ज्योति बीमा योजना
kind: life_insurance            # life_insurance | accident_insurance | pension | savings | other
who_can_join:
  age_from: 18
  age_to: 50
  needs: [bank_account, aadhaar_linked]
cost:
  amount: 436                   # whole rupees
  every: year                   # year | month | once
  how: auto_debit               # auto_debit | cash | other
dates:
  cover_from: "06-01"           # month-day the cover year starts
  pay_by: "05-31"
benefit: "₹2 lakh to the nominee on death, any cause"
documents: [bank_passbook, aadhaar_card]
where_to_apply: [bank_branch, bank_mitra]
source: https://jansuraksha.gov.in/   # the official page each fact was checked against
checked_on: 2026-12-11
checked_by: ""                  # your name, once you have read it against the source
```

Schemes to cover first: PMJJBY, PMSBY, Atal Pension Yojana, Sukanya Samriddhi Yojana, Public
Provident Fund, Post Office Recurring Deposit. Then any state scheme your pilot area has.

## 4. A prompt for your own agent

If you use another Claude session for section 3.3, give it this, and nothing outside
`backend/app/planner/schemes/` will change:

> Read docs/PROTOTYPE_PLAN.md section 3.3 in this repository. Create one YAML file per scheme in
> `backend/app/planner/schemes/` for PMJJBY, PMSBY, Atal Pension Yojana, Sukanya Samriddhi
> Yojana, Public Provident Fund and the Post Office Recurring Deposit, in exactly that format.
> Take every fact from the scheme's official government page and put that page in `source`. If a
> fact is not on an official page, leave it out and say so at the end. Amounts are whole rupees;
> if the official amount has paise or a range, write the range in `benefit` text and say so.
> Leave `checked_by` empty: a person fills it after reading each file against its source. Write
> only inside `backend/app/planner/schemes/`. Do not commit. At the end, list each file with its
> source link and anything you were unsure of.

Recordings (3.1) and photos (3.2) need a person, not an agent.

## 5. Claude's order of work

1. **Her phone on the real server**: joining with a code, her fingerprint (passkey), the
   group's screens on the CRP's and office bearers' own phones (members, office bearers,
   phone codes), and an approval signed for real.
2. **OCR** with Google Cloud Vision, as soon as its key is set: photo, rows read back, her
   "haan", bank reconciliation.
3. **The group phone's remaining screens**: Agenda, Requests (loans and withdrawals), Group
   money, Attention.
4. **Listening with no internet** through Android's own speech recognition, measured with your
   recordings; Sarvam when online, the keypad always.
5. **Twilio** (built): WhatsApp receipts after each turn (with her consent), reminders before a
   meeting, and her balance by phone call.
6. **Reports** as PDFs (built: her passbook with a spoken summary, meeting minutes, year-end
   accounts; the audit pack later). WeasyPrint on our own server, no outside service; on the
   phone the PDF opens in the phone's own viewer (the `Files` plugin).
6a. **Her voice home** (built): "Sakhi se boliye" on her khata; online Gemini picks the screen,
   offline keyword rules and then the phone's own small model (multilingual MiniLM, measured at
   12 ms a sentence on a laptop); "Loan maangiye" on her own phone, read back, then her "haan".
7. **Planner** (built: goals, bank-loan and fund readiness, schemes from the files in 3.3, which
   wait for your `checked_by`) and **livelihoods** (built: her income diary and Lakhpati progress),
   with her phone's screens (Mere lakshya, Yojanaayein, Meri kamaai, Bhasha aur awaaz). **Ask Sakhi**
   (built): one button on every screen. Online the server's Gemini runs the app's own tools in a
   sandbox (`backend/app/assistant/sakhi.py`: her role decides the tools, reads change nothing, a
   draft's amount must be one she said, every number it says must come from the tools); offline,
   or with no `GEMINI_API_KEY`, the phone's own rules and model open the screen she asks for.
8. **Razorpay** UPI with automatic match.
9. **Federation** (built: VO and CLF dashboards in totals with alerts and a next step, the seal inbox
   with each SHG's books re-checked, CIF asked by the SHG, signed by the VO's own office bearers and
   repaid after the VO's "haan"; "Gram sangathan" on a VO office bearer's own phone, and Sakhi's
   `federation_overview`). A VO's people come in with `python -m app.identity.enrolment --name …
   --vo-name … --role president --link-shg <SHG id>`. The bookkeeper's and CRP's console screens in a
   browser wait for passkey sign-in there; today they use their own phones ("Samooh sambhaliye").
10. **More languages** with Sarvam translation; **hardening** (docs/ANDROID_APP.md section 14).
    - 10a, the server (built): each request says her language (`X-Language`, `app.core.language`);
      `say` speaks it and says a phrase it does not have yet whole in Hindi; number words and months
      come from the pack's lexicon (Marathi: "शंभर", "दोनशे"). A pack is spoken once it has
      `phrases.json`: `python -m app.voice.translate --to mr` writes it with Sarvam's `mayura:v1`
      (needs `SARVAM_API_KEY`; `{name}` and the numbers' slots are kept; resumes where it stopped;
      marked machine-made until a person who speaks it fills `checked_by`). Then
      `python -m app.voice.phone_fixtures` copies the phone's share.
    - 10b, the phone (built for speaking): read-back and phrases in her language with the same
      Hindi fallback, the phone's Marathi number words checked against the server's, `X-Language` on
      every request, and Marathi in Bhasha aur awaaz once its phrases are on the phone.
      Marathi's 721 lines were translated on 2026-12-12 (697; the 24 Sarvam could not keep a slot in
      stay in Hindi), waiting for a Marathi speaker's `checked_by`. In Marathi she may answer "हो",
      "नाही", "बरोबर नाही" as well as "haan" (server and phone, the same fixtures).
    - 10c: hearing Marathi amounts (the parser, server and phone, with fixtures), then listening and
      the voice in `mr-IN` (the Android plugins are Hindi only today).
    - 10d: hardening.

Each part is committed on its own, with both test suites passing, and checked on the phone.

## 6. Later: our own services (contracts already in the server)

When a hosted service is replaced, the new server must answer exactly this, and its address goes
in the setting named. Run each on its own Lightsail server in Mumbai, with its firewall open only
to `52.66.156.218`, packaged as a Docker image with a README.

| Service | Request | Reply | Setting |
| --- | --- | --- | --- |
| OCR | `POST /ocr`, multipart `file` (photo), `languages` (`hin+eng`) | `{"text": "one passbook line per line"}` | `OCR_SERVER_URL` (used before Google Vision) |
| Speech | `POST /transcribe`, multipart `file` (audio), `language` (`hi`), `expect` (`amounts`, `yes_no`) | `{"alternatives": [{"text": "...", "confidence": 0.93}]}` | `SPEECH_SERVER_URL` (used before Sarvam) |
| Voice match | `POST /embed`, multipart `file` (audio) | `{"embedding": [numbers], "live": 0.0-1.0}` | to be added |
| Fingerprint log | `POST <url>`, JSON `{"day", "root", "seal_count"}` | `2xx`, optionally `{"id": "..."}` | `FINGERPRINT_LOG_URL` |

Rules for them: open licences only (Apache, MIT, BSD), versions pinned, no keys in code, and no
logging of audio, photos, names or amounts.

## 7. Where things are

```
docker-compose.yml               the app, the worker and PostgreSQL; every setting the app reads is listed here
deploy/                          the server: docker-compose.prod.yml (Caddy, HTTPS), setup.sh, set-key.sh
.env.example                     every setting, with what it does (empty values)
backend/app/<module>/            one package per module (CLAUDE.md, "Module boundaries")
backend/app/bank/passbook_scan.py      passbook photo -> rows (OCR is called here)
backend/app/voice/providers/           Sarvam, Gemini, our speech server, Wispr
backend/app/planner/schemes/           scheme facts (section 3.3)
frontend/src/                    the app (screens, store, flow, voice, offline, native)
frontend/android/                the Android app (Capacitor, our own Java plugins)
samples/                         test material, ignored by git (section 3)
```

A new setting is added in four places, always together: `backend/app/core/settings.py`,
`docker-compose.yml` (the app's `environment`), `.env.example`, and this document.
