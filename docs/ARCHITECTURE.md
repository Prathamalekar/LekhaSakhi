> **Superseded.** This guide describes the hackathon (Round 2) version of the app.
> [PRODUCT_SPEC.md](PRODUCT_SPEC.md) replaces it as the source of truth. Read this file only to
> understand older code; where the two disagree, PRODUCT_SPEC.md wins.

# Bolti Bahi: Round 2 architecture and build guide

Nov 27, 2026 · @pratham

## At a glance

For Round 2 we build one flow that works end to end. A bookkeeper runs
one self-help group (SHG) meeting on one shared phone. Each member says
her payment, the app reads it back, she says "haan", and the meeting
ends with a cash check. Balance questions, LokOS-style export and extra
languages are stretch goals, not the core.

**Stack in one line:** React + Vite + TypeScript + Tailwind for the
screens, Python FastAPI + SQLite for the logic and storage, the
browser's built-in speech for listening and speaking, all in one Docker
container started with one command.

| Decision | What we chose | Why it matters |
|----|----|----|
| Starts with no keys | The default path uses only free browser speech and our own rule-based understanding. Keyed services (Sarvam speech, an LLM) are optional add-ons that show "key not set". | The rules require it, and it answers the deck's question on what happens if a service gets costly or stops. |
| AI never touches money | Speech becomes text. Our own code turns text into amounts and does every calculation in whole rupees. | A misheard ₹500 is someone's savings. Deterministic code can be tested; a model can't be trusted with balances. |
| Nothing is saved until she says "haan" | Every entry is pending until the member confirms it. A correction keeps the old value in the history. | This is the product's core promise and the main thing the demo shows. |
| One container, one command | One service serves both the screens and the API. Data lives in SQLite inside a Docker volume, and demo data loads on first start. | Fewer moving parts means fewer ways for the judges' start-up to fail. |
| Listen or speak, never both | The app stops listening while it talks. Every spoken line is written in Devanagari so the Hindi voice pronounces it properly. | Stops the app hearing itself and stops the Hindi voice reading Roman text like English. |

**In scope:** attendance, member turns, read-back, correction, noise and
low-confidence handling, the closing cash check, a ledger view, CSV
export and a demo reset button.

**Out of scope for Round 2:** approving new loans, more than one group,
logins, real LokOS integration and languages beyond Hindi and Hinglish.

## What the Round 2 rules mean for the build

Every rule below becomes something we build or check. The riskiest is
the judges starting the app from a fresh copy, so that one gets an
automatic check on every push (see the file structure).

| Rule | What it means for the build |
|----|----|
| Public GitHub repo | Make the repo public before submitting. Never commit a key: .env stays out of git, and only .env.example with empty values goes in. |
| One-command start with docker-compose.yml | docker compose up --build on a fresh clone must build and serve the main screen at http://localhost:8080 with nothing else installed. |
| Starts without secret keys | Every key is optional. A missing key shows "key not set" for that provider in Settings, and the core flow still runs on browser speech. |
| About 300+ lines of your own code, written during the hackathon | Scaffolding tools are fine. The parser, ledger, voice flow and screens must be ours, committed in small steps between 27 and 30 November so the history shows the work. |
| One core flow, end to end, not a full product | A member's turn, the confirmation and the cash check must work without touching code. Everything else is optional. |
| YouTube demo, 3 minutes or less, public or unlisted | Show real voice in Hindi, one correction, one handled failure and the cash check. Check it plays in a logged-out browser. |
| Pitch deck as a PDF, read as text | Write key points as real text, not images: problem and solution, users and numbers, what it depends on and the fallback for each, launch plan. |
| Live link is optional | A small bonus only. Host on Render's free tier if time allows, never at the cost of the core flow. |
| Submit once, by 30 Nov at 11:59 pm | Plan to submit on the evening of 30 November, after opening all four links in an incognito window. |

## Architecture

The browser listens, speaks and shows the screens. The server
understands what was said, does the money and keeps the register. They
talk over a small JSON API. Every outside service plugs in behind one
adapter and stays off unless its key or model is present.

<img src="./media/image1.png" style="width:6in;height:4.85714in"
alt="architecture · browser, server, optional providers" />

architecture · browser, server, optional providers

Everything above the dashed box runs with no keys. The ledger is
highlighted because it is the one part no AI model may touch.

| Part | Runs in | Job | Built with |
|----|----|----|----|
| Screens and voice flow | Browser | Shows the meeting screens and runs the turn-by-turn flow as a state machine. Decides when to listen and when to speak. | React, Vite, TypeScript, Tailwind |
| Listening (default) | Browser | Turns the member's speech into text, with alternatives and a confidence score. | Web Speech API set to Hindi (hi-IN) |
| Speaking (default) | Browser | Reads a Devanagari sentence aloud and reports when it has finished. | speechSynthesis with a hi-IN voice |
| Mic level | Browser | Live level bar, a noise check at meeting start, "too noisy" detection. | Web Audio API |
| Understanding | Server | Text into amounts and their types, yes or no, which field is wrong, the cash count. Returns the exact sentence to say back. | Python rules, no AI |
| Ledger | Server | Interest-first split, balances, unusual-amount checks, cash reconciliation. | Python, whole rupees only |
| Storage | Server | Group, members, meetings, attendance, transactions and an event history. | SQLite file in a Docker volume |
| Export | Server | One CSV per meeting. | Python standard library |
| Optional providers | Server | Better Indian-language listening and speaking (Sarvam), offline listening (Vosk), help with messy sentences (an LLM). | One adapter each, off by default |

Understanding sits on the server for three reasons. The language rules
and the money rules live in one place. They can be tested with plain
unit tests. And keys for optional providers never reach the browser.
Later, the same rules can move onto the phone for fully offline use.

## One member's turn, end to end

A turn is: the app asks, the member answers, the server understands, the
app reads it back, and she confirms. Only her "haan" saves anything. A
turn can never block the meeting: after three failed tries, the tile
turns yellow ("needs recheck") and the bookkeeper moves on.

<img src="./media/image2.png" style="width:6in;height:5.74107in"
alt="one member&#39;s turn · two checks, two loops" />

one member's turn · two checks, two loops

A miss never saves anything. It loops back to asking, and after three
tries the bookkeeper moves on to the next member.

**Turn-taking rule:** the mic is closed while the app speaks. It opens
about a third of a second after speech ends, so the app never hears
itself. Every spoken line is also shown on screen in large Roman
Hinglish.

| Step | App says (spoken in Devanagari) | Listens for | Time limit | What happens next |
|----|----|----|----|----|
| Start meeting | "बैठक शुरू। जो दीदी आई हैं, उनके नाम पर टैप करें।" Then measures 2 seconds of room noise. | Taps only | None | Bookkeeper taps present members, then "Aage". |
| Select member | "सुनीता जी, आज कितना जमा कर रही हैं?" | A sentence with amounts | 8 seconds | Transcript and alternatives go to the server to be understood. |
| Understood | Nothing yet | None | None | The server returns one result: clear, only a total, unclear, unusual, too noisy or two speakers. |
| Only a total | Nothing extra: the server splits it by definition (bachat first, then kisht if she has a loan) and goes straight to the read-back | None | None | Read-back. |
| Unclear or low confidence | "मैंने शायद \_\_\_ सुना। सही है?" | Yes or no | 5 seconds | Yes goes to read-back. No asks again. |
| Too noisy or empty | "आवाज़ साफ़ नहीं आई, फ़ोन पास लाकर दोबारा बोलिए।" | Amounts | 8 seconds | Second failure opens the number keypad. |
| Unusual amount | "यह रकम आम से अलग है, सही है?" | Yes or no | 5 seconds | Yes goes to read-back. No asks again. |
| Two speakers or two names | "एक-एक करके बोलिए।" | Amounts | 8 seconds | The turn is discarded and asked again. |
| Read-back | "सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?" | Yes or no | 5 seconds | Yes saves. No asks which amount is wrong. |
| Saved | "दर्ज हो गया।" plus a chime | None | None | Entry is confirmed, tile turns green, back to member select. |
| Which amount is wrong | "कौन सी रकम गलत है, बचत या किस्त?" then "सही रकम बोलिए।" | A field name, then an amount | 5 then 8 seconds | Read-back again. The old value is kept in history as corrected. |
| Silence | "बोलिए, या माइक दोबारा दबाइए।" | Same as before | Same as before | Counts as one failed try. |
| Close meeting | "आज कुल जमा Z रुपये। खजांची जी, नकद गिनकर बोलिए।" | The counted amount | 8 seconds | Server compares expected and counted cash. |
| Cash matches | "हिसाब मिल गया।" | None | None | Summary screen. |
| Cash differs | "Z होना चाहिए, आपने W बताया। अंतर D रुपये।" | None | None | Members with corrections turn yellow for a recheck. |
| Balance question (button on the member screen) | Her savings on "मेरा कितना जमा है?". Her loan only on "मेरा बाकी बताओ". | The question | 5 seconds | Balances are never spoken unless she asks. |

## Speech and language layer

Listening defaults to the browser's built-in Hindi recognition.
Understanding is our own rule-based code that reads Devanagari, Roman
Hinglish, digits and English number words. Better or offline speech
engines plug in behind the same interface.

### Listening options

| Option | Key needed | Works offline | Notes | Role |
|----|----|----|----|----|
| Browser speech recognition, Hindi (hi-IN) | No | Plan for no | Depending on the browser, audio may go to a server-based service, and then it won't work offline ([MDN](https://developer.mozilla.org/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)). Chrome and Edge only. | Default |
| Same API with on-device mode (processLocally) | No | Yes, once a language pack is installed ([MDN](https://developer.mozilla.org/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)) | Hindi pack availability varies by machine. Test it; don't depend on it. | Nice extra |
| Sarvam speech-to-text | Yes, SARVAM_API_KEY | No | About ₹0.49 a minute pay-as-you-go. New verified users get ₹100 of credit ([Sarvam pricing](https://docs.sarvam.ai/api/getting-started/pricing)). | Optional upgrade for accents and code-mixing |
| Vosk small Hindi model vosk-model-small-hi-0.22 | No | Yes | 42 MB, Apache 2.0. Word error rate is about 21 to 25%, so restrict it to our small vocabulary ([Vosk models](https://alphacephei.com/vosk/models)). | Optional offline profile |
| Wispr Flow API | Yes | No | Exclusive access only, and it expects base64 16 kHz WAV ([Wispr quickstart](https://api-docs.wisprflow.ai/quickstart)). | Ask the organisers on Discord whether participants get access |

For server-side engines, the browser records 16 kHz mono WAV itself, so
no converter is needed in the container. Vosk and Wispr both take that
format.

### Speaking

- Default: the browser's speech synthesis with a voice whose language
  starts with "hi". In Chrome the voice list loads late, so wait for the
  voiceschanged event before choosing
  ([MDN](https://developer.mozilla.org/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)).

- No Hindi voice found: show the line in large text, play a chime, and
  say so in Settings.

- Optional: Sarvam text-to-speech, about ₹3 per 1,000 characters for
  Bulbul v3 ([Sarvam
  pricing](https://docs.sarvam.ai/api/getting-started/pricing)).

- Every spoken line is Devanagari. Amounts are spoken as whole words
  that our code writes ("चार हज़ार पाँच सौ पचास"), never digit by digit.
  Speech rate 0.9.

- The first sound must follow a tap, because browsers block audio that
  starts on its own. The "Meeting shuru karein" tap unlocks it.

### How the server understands a sentence

1.  **Clean up.** Normalise Unicode, drop punctuation, lowercase Roman
    text, and unify spelling variants (हाँ and हां, नहीं and नही, किस्त and
    किश्त, ज़ and ज).

2.  **Use what the app expects.** The browser says what answer it is
    waiting for: amounts, yes or no, a field name, one amount, the cash
    count, or a balance question. Only that parser runs.

3.  **Read numbers.** Digits ("100", "1,500"), Hindi in both scripts,
    and English ("five hundred"). Hindi 1 to 99 are irregular, so keep a
    full lookup table. Handle fractions: डेढ़ सौ 150, ढाई सौ 250, साढ़े तीन
    सौ 350, सवा सौ 125, पौने दो सौ 175, plus हज़ार and लाख.

4.  **Attach a type to each number.** Use the nearest keyword: bachat,
    saving, jama mean savings; kisht, EMI, installment, loan bharna mean
    repayment; jurmana, fine, penalty mean fine. A number with no
    keyword is "only a total".

5.  **Check the alternatives.** Chrome can return several guesses. Use
    the first that makes a valid result. If the top guesses disagree on
    an amount, treat it as a sound-alike.

6.  **Validate.** Whole rupees from 0 to 50,000. Savings other than the
    group's usual ₹100, a repayment above loan plus interest, or an
    amount that isn't a multiple of 10 is "unusual": ask, don't reject.

7.  **Answer.** Return the result type, the fields, the Devanagari
    sentence to speak and the Roman line to show.

### Yes and no words

| Means | Devanagari | Roman and English |
|----|----|----|
| Yes | हाँ, हां, हा, जी, हाँ जी, सही, सही है, ठीक है | haan, ha, ji, sahi, theek hai, yes, ok |
| No | नहीं, नही, ना, गलत | nahi, nahin, na, galat, no |

Both or neither in one answer means ask again.

### How each failure is detected

- **Too noisy:** the mic level stays well above the room level measured
  at the start for 2 seconds, or the transcript comes back empty.

- **Low confidence:** the browser's confidence is below 0.7. Chrome
  sometimes reports 0, which means unknown, not low: then rely on the
  parse checks.

- **Sound-alikes:** सौ and साठ (100 and 60), पचास and पचहत्तर (50 and
  75), तीस and तीन सौ (30 and 300), सत्तर and सत्रह (70 and 17), चालीस and
  चार सौ (40 and 400). Always read back slowly with the amount
  highlighted.

- **Two speakers:** two member names, or two different savings amounts,
  in one transcript.

- **Strong accent:** the bookkeeper may repeat the words, but the yes or
  no must still come from the member.

**Optional AI helper:** only when the rules return "unclear" and a key
is set. It must return JSON only, and its answer goes through the same
validation and read-back. It never calculates balances.

## Money, data and records

All money is stored as whole rupees in integer columns. A repayment pays
interest first. Every attempt is kept in an append-only history, so a
correction never erases what was heard.

### Tables

| Table | Fields | Notes |
|----|----|----|
| group | id, name, savings_per_meeting, interest_rate_percent_per_month, meeting_frequency | One group in the prototype: ₹100 savings, 1% a month, monthly |
| member | id, group_id, name_roman, name_devanagari, aliases, savings_total, loan_principal | Devanagari names are spoken and matched against speech. Roman names are shown. Aliases hold other spellings the recogniser produces. |
| meeting | id, group_id, date (India time), status (open or closed), expected_cash, counted_cash |  |
| attendance | meeting_id, member_id, present |  |
| transaction | id, meeting_id, member_id, type (savings, interest, principal, fine), amount, status (pending, confirmed, corrected), transcript, alternatives, confidence, source (browser, sarvam, vosk, keypad), created_at | One spoken payment can create up to four rows |
| event | id, meeting_id, member_id, kind (heard, understood, read_back, confirmed, rejected, corrected, cash_counted), detail, created_at | Append-only: never updated or deleted |

### Definitions

- **Bachat (savings):** each member's own fixed deposit at every meeting (the group's
  "savings per meeting"). It is her money: it grows her savings balance, forms the
  group's money that is lent out, and is returned to her if she leaves.
- **Kisht (instalment):** repayment of a loan she took from the group. It pays the
  interest due first (group earnings) and then reduces her loan principal. A member
  with no loan has no kisht.
- **Jurmana (fine):** a penalty paid to the group. Group earnings.
- **Why both are asked:** bachat and kisht go to different places (her savings vs her
  loan and the group's earnings), so a payment must be split before it is recorded.
- **Khata (group fund):** the money the group has available to lend. It is not a
  separate balance: khata = everyone's total bachat + group earnings (opening earnings,
  plus all confirmed interest and fines) − loans currently out with members.

### Money rules

1.  Whole rupees as integers. No floating-point numbers anywhere in the
    money path.

2.  Interest due at a meeting is the monthly rate on the outstanding
    principal, divided by meetings per month (monthly 1, fortnightly 2,
    weekly 4), rounded to the nearest rupee.

3.  A repayment pays the interest first. The rest reduces the principal,
    which never goes below zero. Anything above principal plus interest
    can't be kisht, so it is moved to her bachat and read back first
    (a member with no loan: the whole amount is bachat).

4.  A repayment smaller than the interest due counts entirely as
    interest, and the screen shows the shortfall. Carrying unpaid
    interest forward is out of scope.

5.  Balances change only when an entry is confirmed. Pending entries
    don't count toward the cash check.

6.  Expected cash is the sum of confirmed savings, repayments and fines
    in this meeting. Loan payouts are out of scope.

7.  A correction marks the old entry "corrected" and adds a new one.
    Nothing is overwritten.

8.  The khata is computed, never stored: total bachat + earnings − loans
    out. A confirmed payment changes it through her savings, her loan and
    the earnings, so nothing is counted twice.

9.  LekhaSakhi can propose three khata actions by voice: give a loan from
    the khata (her loan up, so the khata goes down), return savings (her
    savings down) and add savings (her savings up). Each is pending until
    "haan" and is checked again on confirmation: never more than the khata
    holds, never more than her savings. The amount always comes from our
    own number parser, never from a model. The meeting cash check is
    unchanged: khata actions are not part of today's collection.

10. A total with no split ("छह सौ") is split by definition: bachat first,
    up to the group's savings per meeting, and the rest is kisht if she has
    a loan (otherwise all bachat). The read-back says both amounts, so she
    can still say "nahi" and correct either.

### Worked examples (these become tests)

| Case | What is said | Expected result |
|----|----|----|
| Sunita pays | "Sau bachat, paanch sau kisht", then "haan" (loan ₹5,000) | Savings ₹2,500. Interest ₹50, principal ₹450, loan ₹4,550. |
| Meena pays | "Bachat sau, kisht dedh sau", then "haan" (loan ₹3,000) | Savings ₹2,300. Interest ₹30, principal ₹120, loan ₹2,880. |
| Correction | Sunita's read-back, then "nahi", "kisht", "chaar sau" | Repayment ₹400. The ₹500 entry stays in history as corrected. |
| Cash short | Sunita ₹600, Rekha ₹100, Meena ₹250 confirmed; treasurer says "aath sau pachaas" | Expected ₹950, counted ₹850, difference ₹100. |

### Demo data (invented, no real members)

backend/seed/jai_maa_durga_shg.json holds the group "Jai Maa Durga SHG"
and ten members. It loads automatically when the database is empty and
again when "Reset demo" is pressed.

| Member (Roman) | Member (Devanagari) | Savings (₹) | Loan (₹) |
|----------------|---------------------|-------------|----------|
| Sunita         | सुनीता               | 2,400       | 5,000    |
| Rekha          | रेखा                 | 2,400       | 0        |
| Meena          | मीना                | 2,200       | 3,000    |
| Kiran          | किरण                | 2,400       | 0        |
| Pushpa         | पुष्पा                | 1,900       | 4,000    |
| Anita          | अनीता               | 2,400       | 0        |
| Savitri        | सावित्री             | 2,300       | 2,000    |
| Gita           | गीता                | 2,400       | 0        |
| Lalita         | ललिता               | 2,100       | 2,000    |
| Kamla          | कमला                | 2,000       | 3,000    |

### Export

One CSV per meeting, one row per member: date, group, member, savings,
interest, principal, fine, status. Call it "LokOS-style", not "LokOS
format", because we haven't confirmed LokOS's import format.

## API surface

The browser and server share 17 small JSON endpoints under /api. The
server always returns the exact sentence to speak, so all Hindi wording
lives in one place. There is no login: the prototype is one group on one
device.

| Endpoint | Takes | Returns | Used when |
|----|----|----|----|
| GET /api/health | Nothing | ok | Docker health check and the CI start-up test |
| GET /api/config | Nothing | Each provider as ready, key not set or not running, plus the app version. Never a key. | App start and the Settings screen |
| GET /api/phrases | Nothing | Every fixed sentence by name, in Devanagari (to speak) and Roman (to show) | App start |
| GET /api/group | Nothing | Group rules, the khata (total bachat, earnings, loans out, available), and members with balances; error no_group (404) until a group is created | Member grid, app start |
| POST /api/group | Name, savings per meeting, interest % per month, meeting frequency, optional opening earnings | Creates the group, or updates its name and rules | First-run setup, group settings |
| POST /api/members | Roman name, optional Devanagari name, opening savings and loan | The new member | Members screen |
| DELETE /api/members/{id} | Nothing | ok; refused (has_history) once she has any entry or event | Members screen |
| GET /api/meetings | Nothing | Recent meetings, newest first, with status, expected and counted cash | Home screen |
| POST /api/meetings | Optional date; start_new | New meeting id, status open. If a meeting is already open, returns that one with resumed: true and who is present, so a page reload never loses the meeting. With start_new: true, the open meeting is closed first (its pending entries never count) and a new one starts | Start meeting, resume, and the "Nayi meeting" button |
| PUT /api/meetings/{id}/attendance | Ids of present members | ok | After attendance taps |
| POST /api/understand | Meeting id, member id, what answer is expected, transcript, alternatives, confidence, source | Result type, amounts, the sentence to speak, the line to show, warnings | Every listening step |
| POST /api/transactions | Meeting id, member id, amounts, transcript, source | A pending entry (up to four rows: savings, interest, principal, fine), its id, a preview of the interest and principal split, any unusual reasons, and the read-back sentence. Any earlier pending entry for the same member in this meeting is marked corrected first | After a clear result, before read-back |
| POST /api/transactions/{id}/confirm | Nothing. {id} is any pending row of the member's entry | Updated balances and "दर्ज हो गया". Confirms all of that member's pending rows in the meeting | After "haan" |
| POST /api/transactions/{id}/correct | Field and new amount | A new pending entry with a new read-back; the old rows for that field marked corrected | After "nahi" |
| GET /api/meetings/{id}/summary | Nothing | Expected cash and each member's status | Closing the meeting |
| POST /api/meetings/{id}/cash-count | Counted amount | Match or the difference, the sentence to speak, members to recheck | After the treasurer speaks |
| GET /api/members/{id}/balance | Savings or loan | The sentence to speak | Balance question |
| GET /api/meetings/{id}/export.csv | Nothing | The CSV file | Ledger screen |
| POST /api/stt | 16 kHz WAV and a provider name | Transcript, alternatives, confidence; "key not set" or "not running" if unavailable | Only when a server-side engine is chosen |
| POST /api/tts | Text | Audio; "key not set" if unavailable | Only when server-side speech is chosen |
| POST /api/assistant/ask | Question or command text and Chrome's alternatives; optional meeting id and the member the last answer was about | The answer to speak (Devanagari) and show (Roman), which tool answered (balance, today's totals, who hasn't paid, a member's payment today, group overview, group fund, meeting notes, a meeting summary or open question about the meeting (Gemini reads the notes JSON without the ledger figures; our code adds attendance and money), or a proposed loan, withdrawal or deposit waiting for haan), and how: rules (no tokens) or Gemini (one function call). Every amount comes from the ledger or our parser, never from the model | The "LekhaSakhi se poochhiye" button |
| POST /api/assistant/actions/{id}/answer | The spoken or tapped reply (haan or nahi) | Confirmed (balances and fund updated, the sentence to speak), cancelled, or unclear (ask again) | After LekhaSakhi reads back a loan, withdrawal or deposit |
| POST /api/demo/reset | with_demo (default true) | Wipes everything; reloads the demo group, or leaves the app empty when with_demo is false | "Try with demo group" and "Start over" |

Meeting notes add nine more endpoints under /api/meetings/{id}/utterances and
/api/meetings/{id}/notes; they are listed in docs/NOTES_ARCHITECTURE.md ("Storage and API").
POST /api/understand also accepts expect: notes_action (remove or correct a notes item).

Errors share one shape: a code, a short Roman message, and a sentence to
speak when the member should hear it. The keypad fallback uses the same
transaction endpoints with source set to keypad, so both paths end in
the same confirmation.

## Docker and configuration

One service, one image, one port. docker compose up --build builds the
screens, installs the server, loads demo data and serves everything at
http://localhost:8080. Nothing outside the repo is needed, and no large
file is downloaded during the build.

### What docker-compose.yml must contain

- One service named app, built from the Dockerfile at the repo root.

- A port mapping from host port \${APP_PORT:-8080} to container port
  8080, so a judge with 8080 busy can change it.

- A named volume bolti-data mounted at /data, where the SQLite file
  lives. Data survives restarts, and "Reset demo" restores the seed.

- Every variable written with an empty default, for example
  \${SARVAM_API_KEY:-}. Compose takes the value from .env if it exists
  and otherwise uses the default ([Docker
  docs](https://docs.docker.com/compose/env-file/)).

- **No plain env_file: .env line.** A listed env file is required by
  default, and a missing one stops start-up ([Compose
  issue](https://github.com/docker/compose/issues/9181)). It can be
  marked required: false, which only works on Compose 2.24.0 or newer
  ([Docker
  docs](https://docs.docker.com/compose/environment-variables/set-environment-variables/)).
  The judges won't have a .env.

- A health check that calls /api/health every 10 seconds, and restart:
  unless-stopped.

- An optional second service, asr-offline (Vosk), under a Compose
  profile named offline. It starts only with --profile offline, so the
  default start never depends on it.

### What the Dockerfile does

1.  **Build the screens.** Start from the official Node 24 LTS slim
    image ([Node.js releases](https://nodejs.org/about/releases/)).
    Install exactly what package-lock.json lists, then build static
    files.

2.  **Run the server.** Start from the official Python 3.12 slim image.
    Install the pinned requirements.txt, copy in the backend, the seed
    data and the built screens, switch to a non-root user, and start
    Uvicorn on 0.0.0.0 port 8080.

3.  **Keep it light.** No dev tools in the final image, no database
    baked in, no model downloads. Both base images support Apple Silicon
    and Intel/AMD, so one file builds on either.

### Environment variables (all optional)

| Variable | Default | What it does |
|----|----|----|
| APP_PORT | 8080 | Host port |
| DATA_DIR | /data | Where the SQLite file lives |
| TZ | Asia/Kolkata | Meeting dates in India time |
| SEED_ON_START | false | Load the demo group when the database is empty. Off by default: the app starts empty and the user creates their own group, with the demo group one tap away |
| STT_PROVIDER | browser | browser, sarvam or vosk |
| TTS_PROVIDER | browser | browser or sarvam |
| SARVAM_API_KEY | empty | Turns on Sarvam listening and speaking |
| LLM_PROVIDER | none | none or anthropic |
| ANTHROPIC_API_KEY | empty | Turns on the AI helper for unclear sentences |
| VOSK_URL | empty | Address of the offline listening service, when that profile runs |
| LOG_LEVEL | info | How much the server logs |
| GEMINI_API_KEY | empty | Turns on Gemini drafting of meeting notes. Empty means template notes |
| GEMINI_MODEL | gemini-3.8-flash | Which model drafts the notes |
| GEMINI_FALLBACK_MODEL | gemini-3.5-flash-lite | Tried when the main model is overloaded, rate-limited or erroring (503/500/429). "none" turns it off |
| NOTES_TIMEOUT_SECONDS | 30 | How long to wait for Gemini |
| NOTES_MAX_UTTERANCES | 2000 | The most transcript lines sent in one request |

The server reads these once at start, and /api/config reports what is
on. A provider chosen without its key falls back to the browser and
shows "key not set".

### The start-up test the judges will effectively run

1.  Clone the repo into a new, empty folder.

2.  Run docker compose up --build with no .env file.

3.  Open http://localhost:8080 in Chrome. The main screen shows, and
    Settings says "key not set" for Sarvam and the AI helper.

4.  Complete one member's turn, using the keypad if there is no mic.

5.  Run docker compose down -v, start again, and check the demo data
    reloads.

### Pitfalls

- **Mic needs a secure page.** http://localhost works. Opening
  http://laptop-ip:8080 on a phone does not get the mic. Use the HTTPS
  live link or a tunnel for phone tests.

- **Windows line endings.** Add a .gitattributes that forces LF, so
  files edited on Windows don't break the build.

- **Port clashes.** If 8080 is taken, APP_PORT=8090 docker compose up
  must just work.

## File structure

One repo with three working folders: backend (understanding, money,
storage), frontend (screens, voice, flow) and offline-asr (optional).
Root files make it start with one command, and CLAUDE.md holds the rules
every agent must follow.

bolti-bahi/\
├── docker-compose.yml\
├── Dockerfile\
├── .dockerignore\
├── .gitignore\
├── .gitattributes\
├── .env.example\
├── README.md\
├── LICENSE\
├── CLAUDE.md\
├── .github/workflows/ci.yml\
├── docs/\
│ ├── ARCHITECTURE.md\
│ ├── VOICE_FLOW.md\
│ ├── DEMO_SCRIPT.md\
│ └── DECK_NOTES.md\
├── backend/\
│ ├── requirements.txt\
│ ├── requirements-dev.txt\
│ ├── app/\
│ │ ├── main.py\
│ │ ├── settings.py\
│ │ ├── db.py\
│ │ ├── models.py\
│ │ ├── schemas.py\
│ │ ├── seed.py\
│ │ ├── routes/ health, config, group, meetings, understand,\
│ │ │ transactions, members, speech, demo\
│ │ ├── language/ lexicon_hi.json, phrases_hi.json, normalize.py,\
│ │ │ numbers.py, amounts.py, intents.py, speak_numbers.py\
│ │ ├── ledger/ engine.py, reconcile.py\
│ │ ├── export/ csv_export.py\
│ │ └── providers/ base.py, registry.py, sarvam.py, vosk_client.py,
llm_helper.py\
│ ├── seed/jai_maa_durga_shg.json\
│ └── tests/\
│ ├── fixtures/utterances.csv\
│ └── test_numbers.py, test_amounts.py, test_intents.py,\
│ test_ledger.py, test_api_flow.py\
├── frontend/\
│ ├── package.json, package-lock.json, vite.config.ts, tsconfig.json,
index.html\
│ └── src/\
│ ├── main.tsx, App.tsx, index.css\
│ ├── api/ client.ts, types.ts\
│ ├── flow/ states.ts, machine.ts, machine.test.ts, useMeetingFlow.ts\
│ ├── voice/ types.ts, browserListener.ts, serverListener.ts,\
│ │ wavRecorder.ts, speaker.ts, micLevel.ts, chime.ts, capabilities.ts\
│ ├── screens/ Home, Attendance, MemberGrid, Turn, Summary, Ledger,
Settings\
│ └── components/ MicButton, LevelBar, AmountCard, MemberTile, Keypad,\
│ StatusBanner, SpokenLine, TryWithoutMic\
└── offline-asr/ (optional, profile "offline")\
├── Dockerfile\
├── server.py\
└── README.md

### Root files

| File | Objective |
|----|----|
| docker-compose.yml | One-command start: the app service, port, data volume, health check, variables with empty defaults, the optional offline profile. |
| Dockerfile | Two stages: build the screens with Node, then run the server with Python and serve those screens. |
| .dockerignore | Keeps node_modules, build output, .env, .git, local data and test recordings out of the image. |
| .gitignore | Keeps .env, node_modules, dist, caches and the local database out of git. |
| .gitattributes | Forces LF line endings so Windows edits don't break the build. |
| .env.example | Every optional variable with an empty value and a one-line comment. The only env file in git. |
| README.md | One-command start, browser needs (Chrome or Edge, mic on localhost), a 60-second demo path, the provider table, known limits. |
| LICENSE | MIT, so the public repo is clearly reusable. |
| CLAUDE.md | Rules for every agent: no AI in money math, whole rupees, Devanagari for speech, mic closed while speaking, no keys in code, tests must pass. |
| .github/workflows/ci.yml | On every push: run backend and frontend tests, build the image, start it with no keys and call /api/health. This is the fresh-clone test, automated. |

### Backend (Python, FastAPI)

| File | Objective |
|----|----|
| requirements.txt | Pinned runtime packages only. |
| requirements-dev.txt | Test tools (pytest, httpx). Never installed in the final image. |
| app/main.py | Creates the app, adds the routes, serves the built screens with a fallback to index.html, seeds data on first start. |
| app/settings.py | Reads environment variables once. Works out which providers are usable. Never logs a key. |
| app/db.py | Opens the SQLite file under DATA_DIR and creates tables. |
| app/models.py | The six tables from the money section. |
| app/schemas.py | Request and response shapes for every endpoint. |
| app/seed.py | Loads and resets the demo group. |
| app/routes/\*.py | One file per area, matching the API table. Thin: they call the language and ledger modules. |
| app/language/lexicon_hi.json | Number words, type keywords, yes and no words, spelling variants and sound-alike pairs, in Devanagari and Roman. |
| app/language/phrases_hi.json | Every fixed sentence the app speaks (Devanagari) and shows (Roman). The single source of wording. |
| app/language/normalize.py | Clean-up: Unicode, punctuation, case, spelling variants. |
| app/language/numbers.py | Spoken number phrases in any script into an integer. |
| app/language/amounts.py | Finds each amount and its type in a sentence, and decides clear, only a total, unclear or two speakers. |
| app/language/intents.py | Yes, no, which field, balance question, cash count. |
| app/language/speak_numbers.py | Integer into Hindi words for speech (4,550 into "चार हज़ार पाँच सौ पचास") and into Roman for the screen. |
| app/ledger/engine.py | Interest-first split, balance updates on confirm, unusual-amount checks. Whole rupees only. |
| app/ledger/reconcile.py | Expected cash, comparison with the counted cash, the list of entries to recheck. |
| app/export/csv_export.py | The LokOS-style CSV for one meeting. |
| app/providers/base.py | The interfaces: transcribe audio, speak text, help with an unclear sentence. |
| app/providers/registry.py | Picks the provider from settings, falls back to the browser, reports status to /api/config. |
| app/providers/sarvam.py | Optional Sarvam listening and speaking. |
| app/providers/vosk_client.py | Optional client for the offline listening service, passing our small vocabulary. |
| app/providers/llm_helper.py | Optional AI helper. JSON out only, still validated and read back. |
| seed/jai_maa_durga_shg.json | The demo group's rules and ten members. |
| tests/fixtures/utterances.csv | Real transcripts collected from people's voices, each with the expected result. Grows during testing. |
| tests/test\_\*.py | Numbers, amounts, yes and no, ledger maths (the worked examples) and a whole meeting run through the API. |

### Frontend (React, Vite, TypeScript, Tailwind)

| File | Objective |
|----|----|
| vite.config.ts | Build setup, plus a dev proxy that sends /api to the local server. |
| src/App.tsx | Shows the screen that matches the current flow state. No router needed. |
| src/api/client.ts, types.ts | Typed calls to every endpoint. |
| src/flow/states.ts | The flow as data: every state, event, time limit and retry count from the turn table. |
| src/flow/machine.ts | The transitions. Pure and testable, with no browser code. |
| src/flow/machine.test.ts | Walks the flow: happy path, "nahi" loop, two noise failures to keypad, silence, cash mismatch. |
| src/flow/useMeetingFlow.ts | Connects the machine to the listener, the speaker and the API. Enforces listen-or-speak. |
| src/voice/types.ts | One Listener and one Speaker interface, so engines swap without touching screens. |
| src/voice/browserListener.ts | Web Speech API in Hindi with interim results, several alternatives and a time limit. |
| src/voice/serverListener.ts | Records, sends to /api/stt, returns the same shape as the browser listener. |
| src/voice/wavRecorder.ts | Captures 16 kHz mono WAV in the browser for server-side engines. |
| src/voice/speaker.ts | Speaks Devanagari through the browser voice or server audio. Resolves when speech has ended. |
| src/voice/micLevel.ts | Live level for the bar, the room-noise measurement and the too-noisy check. |
| src/voice/chime.ts | Success and error tones generated with Web Audio, so no audio files are needed. |
| src/voice/capabilities.ts | Checks the browser, secure page, mic permission and Hindi voice, and feeds the status banner. |
| src/screens/\*.tsx | Home, attendance, member grid, turn, summary, ledger and settings. |
| src/components/TryWithoutMic.tsx | A clearly labelled demo helper: sample sentences that drive the same flow when a judge has no mic. Off by default. |
| src/components/\*.tsx (others) | Mic button, level bar, amount card, member tile, keypad, status banner, the spoken line in large text. |

### Optional offline listening service

| File | Objective |
|----|----|
| offline-asr/Dockerfile | Small Python image with Vosk. The model downloads when the service starts, with retries, never at build time. |
| offline-asr/server.py | Takes WAV and an optional word list, returns text. |
| offline-asr/README.md | How to run it with --profile offline and which model it uses. |

## What to download, and from where

You install about eight tools on your machine. Every code library is
pulled automatically by npm and pip inside the Docker build. No account
or key is needed for the core flow.

### On your machine

| Tool | Why | Where from |
|----|----|----|
| Docker Desktop (Mac, Windows) or Docker Engine with the Compose plugin (Linux) | Build and run the app exactly as the judges will | [docker.com](https://www.docker.com/products/docker-desktop/) |
| Git, plus a GitHub account | Public repo and commit history | [git-scm.com](https://git-scm.com/downloads), [github.com](https://github.com) |
| GitHub CLI (optional) | Create the repo and check CI from the terminal | [cli.github.com](https://cli.github.com) |
| Node.js 24 LTS (26 is the newest LTS; either works) | Run the screens locally with hot reload | [nodejs.org](https://nodejs.org/en/download) |
| Python 3.12 | Run the server and tests locally | [python.org](https://www.python.org/downloads/) |
| Google Chrome on the laptop and on an Android phone | The browser speech engine we depend on | [google.com/chrome](https://www.google.com/chrome/) |
| Claude Code and Wispr Flow | Build with agents, dictating prompts by voice | [claude.com/claude-code](https://claude.com/claude-code), [wisprflow.ai](https://wisprflow.ai) |
| OBS Studio | Record the screen with the app's voice audible | [obsproject.com](https://obsproject.com) |
| Cloudflare Tunnel (cloudflared) or ngrok | An HTTPS link to your laptop, so the phone gets the mic | [cloudflare.com](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/), [ngrok.com](https://ngrok.com/download) |

### Installed automatically during the build

| Side | Packages | Notes |
|----|----|----|
| Frontend (npm) | react, react-dom, vite, @vitejs/plugin-react, typescript, tailwindcss with @tailwindcss/vite, lucide-react | lucide-react supplies the icons. No router or state library needed. |
| Frontend, tests only | vitest, @testing-library/react | Never in the final image |
| Backend (pip) | fastapi, uvicorn\[standard\], sqlmodel, httpx, python-multipart | multipart is for the optional audio upload |
| Backend, tests only | pytest | In requirements-dev.txt |
| Backend, optional | sarvamai, anthropic | Only used when their keys are set. Plain HTTP calls with httpx also work. |
| Offline service only | vosk | Lives in offline-asr, not in the main image |

### Optional accounts and models

| Item | What it adds | Where from | Notes |
|----|----|----|----|
| Sarvam API key | Better listening for accents and mixed language, natural Hindi voice | [dashboard.sarvam.ai](https://dashboard.sarvam.ai) | ₹100 of free credit for new verified users ([pricing](https://docs.sarvam.ai/api/getting-started/pricing)). Sarvam also offers a docs MCP server you can connect to Claude Code ([Sarvam docs](https://docs.sarvam.ai/api/getting-started/pricing.md)). |
| Anthropic API key | The AI helper for unclear sentences | [console.anthropic.com](https://console.anthropic.com) | Optional. The core never needs it. |
| Vosk small Hindi model | Offline listening | [alphacephei.com/vosk/models](https://alphacephei.com/vosk/models) | vosk-model-small-hi-0.22, 42 MB, Apache 2.0. Downloaded by the offline service when it starts. |
| Wispr Flow API | The sponsor's own speech engine | [Wispr API quickstart](https://api-docs.wisprflow.ai/quickstart) | Exclusive access. Ask on the hackathon Discord whether participants can get it. |

### Hosting for the optional live link

| Option | Fit | Catch |
|----|----|----|
| Render free web service, deployed from the Dockerfile | Free, HTTPS, builds from GitHub | Sleeps after 15 minutes without traffic and takes about a minute to wake. Its files are wiped on restart, so seed-on-start matters ([Render docs](https://render.com/docs/free)). |
| Hugging Face Docker Space | Not free any more | Creating a Docker Space now needs a paid plan ([Hugging Face docs](https://huggingface.co/docs/hub/en/spaces-overview)). |

Open the Render link once just before judging starts, so it is awake.

## Things that are easy to miss

Most hackathon builds fail on small things: a judge without Chrome, a
video without sound, a key in the history. Each item below is cheap to
handle now and costly to discover on 30 November.

### Browser and voice

- **Judges may not use Chrome or may have no mic.** Show a clear banner
  ("Chrome ya Edge mein kholiye"), and keep the keypad and the "Try
  without mic" helper one tap away. The video carries the voice proof.

- **Ask for mic permission on the Home screen**, with one line
  explaining why, not in the middle of a member's turn.

- **Chrome's recogniser stops itself after a pause.** Treat "ended with
  no result" as silence, not as an error.

- **The Hindi recogniser often returns digits** ("100 रुपये") and writes
  English words in Devanagari ("लोन"). The lexicon needs both forms.

- **Names come back spelled differently** (सुनीता or सुनिता). Keep aliases
  for every member.

- **Laptop speakers feed the laptop mic.** Listen-or-speak handles this,
  but test at real volume in a real room.

- **Big amounts are spoken in hazaar and lakh**, never "million" or
  digit by digit.

### Data

- **A page reload must not lose the meeting.** The server is the source
  of truth: on load, the app resumes the open meeting with its confirmed
  entries.

- **Containers run on UTC by default.** Keep TZ=Asia/Kolkata, or a
  meeting recorded between midnight and 5:30 am gets the previous day's
  date.

- **Audio is not stored**, only transcripts. Say in the README that
  browser speech may send audio to the browser maker's service.

- **Demo data is invented.** Say so in the README, and use no real
  member's name.

### Repo and rules

- **Small commits, 27 to 30 November.** The first commit is the
  scaffold. Don't squash: the history is your evidence for "own code
  written during the hackathon".

- **If a key is ever committed, revoke it at the provider.** Deleting
  the commit isn't enough, because git history keeps it.

- **Commit the lock files** (package-lock.json, pinned requirements.txt)
  so the judges install the same versions you tested.

- **Check the repo from a logged-out browser** to confirm it is really
  public.

- **Tag the submitted commit** (for example round2-submission) and don't
  push risky changes after submitting.

### Demo video

- **Record the app's voice.** Capture desktop audio in OBS, or film the
  phone with a second phone. A silent demo of a voice product fails.

- **Add English captions** for every Hindi line. Not every judge speaks
  Hindi.

- **Use real voices, with their consent**, and show one correction and
  one noise recovery, not only the happy path.

- **Keep it at 3:00 or less.** Upload as unlisted and test playback
  while logged out.

### Pitch deck

- **Write points as text, not screenshots of text.** Export the PDF with
  selectable text.

- **Give every dependency a fallback.** Browser speech falls back to
  Sarvam, Vosk or the keypad. The browser voice falls back to Sarvam or
  on-screen text. The AI helper is simply off. Hosting is plain Docker
  anywhere.

- **Put a cost on a meeting.** If Sarvam listening is switched on, a
  15-member meeting with about 5 minutes of speech costs about ₹2.50 at
  ₹0.49 a minute ([Sarvam
  pricing](https://docs.sarvam.ai/api/getting-started/pricing)).

- **Reuse your Round 1 numbers:** about 10 crore women in about 92 lakh
  groups.

### Wispr Flow

- **Build with it and say so.** Dictate your Claude Code prompts through
  Wispr Flow, and mention it in the README and the deck.

- **Ask about the Wispr API** on the Discord early. If participants get
  access, it becomes one more optional listening provider.

## Plan to 30 November, and the submission checklist

Four days, each ending with one check that must pass before moving on.
Features freeze at noon on 30 November, leaving the afternoon for the
video, the deck and a fresh-clone test. The deadline is 11:59 pm, but
plan to submit in the evening.

<img src="./media/image3.png" style="width:6in;height:2.26786in"
alt="build plan · four days, four checks" />

build plan · four days, four checks

Don't start a day's work until the previous check passes. The
fresh-clone check comes first because it decides whether the judges can
run anything at all.

### 27 November: foundations

- [ ] Create the public repo with the root files, CLAUDE.md, and this
  guide saved as docs/ARCHITECTURE.md.

- [ ] Docker setup serving a placeholder main screen at localhost:8080,
  with CI passing (build, start, health check).

- [ ] Backend: seed data, tables, number reading, amounts, yes and no,
  ledger maths. All worked examples pass as tests.

### 28 November: the voice loop

- [ ] Screens: home, attendance, member grid, turn.

- [ ] Browser listener and speaker, with listen-or-speak, Devanagari
  lines and alternatives.

- [ ] One whole member turn by voice: ask, answer, read-back, "haan",
  saved.

### 29 November: failures and the cash check

- [ ] Correction loop, unusual amounts, only-a-total, noise, silence,
  keypad fallback.

- [ ] Cash check, summary, ledger, CSV, "Reset demo", Settings with "key
  not set".

- [ ] Record 20 to 30 real sentences from 3 to 5 people, add the
  transcripts to the test fixtures, and fix what breaks.

- [ ] If time allows: the Sarvam provider and the Render live link.

### 30 November: ship

- [ ] Freeze features at noon. Run the start-up test from a fresh clone,
  ideally on a second machine.

- [ ] Record the demo with captions and upload it as unlisted.

- [ ] Write the deck and export the PDF.

- [ ] Finish the README, tag the commit, open every link logged out,
  then submit.

### Demo video outline (3 minutes)

1.  **0:00 to 0:20, the problem.** The bookkeeper writes four to seven
    books, and the member can't read her own passbook.

2.  **0:20 to 2:10, a live meeting.** Start, Sunita's turn ending in
    "haan", Meena's turn with a "nahi" correction, one noisy attempt
    recovered, then the cash check.

3.  **2:10 to 2:40, under the hood.** No keys needed, money never
    calculated by AI, speech engines that swap.

4.  **2:40 to 3:00, who it is for and what comes next.**

### Submission checklist (you only get one submission)

- [ ] GitHub repo is public, starts with docker compose up --build,
  needs no keys, and shows the main screen.

- [ ] About 300+ lines of your own code, in commits dated 27 to 30
  November.

- [ ] YouTube video is 3:00 or less, public or unlisted, plays while
  logged out, and the app's voice is audible.

- [ ] Deck PDF in real text covers problem and solution, users and
  numbers, dependencies with fallbacks and cost, and the launch plan.

- [ ] Optional live link opens on a phone over HTTPS and gets the mic
  prompt.

## Working with Claude Code agents

Give every agent this guide and a short CLAUDE.md. Split the work into
four lanes that only meet at the API, and accept a lane only when its
tests pass.

### Rules for CLAUDE.md

1.  Money is whole rupees in integers, calculated only in
    backend/app/ledger. Never by an AI model.

2.  Nothing is saved until the member confirms it.

3.  Every spoken sentence comes from phrases_hi.json or
    speak_numbers.py, in Devanagari.

4.  The mic is closed while the app speaks.

5.  The app must start with no keys. A missing key shows "key not set",
    never an error page.

6.  The API follows the table in this guide. Change the table first,
    then the code.

7.  No new dependency without a reason. Pin every version.

8.  Run the backend and frontend tests before calling a task done.

### Four lanes

| Lane | Owns | Done when |
|----|----|----|
| Language and ledger | backend/app/language, backend/app/ledger, backend/seed, their tests | Every worked example and at least 30 number and sentence cases pass |
| API and storage | backend/app/routes, db.py, models.py, schemas.py, export, providers | test_api_flow.py runs a whole meeting through the API |
| Screens and voice | frontend/src | One whole turn works by voice in Chrome, and the flow tests pass |
| Docker and CI | Dockerfile, docker-compose.yml, .github/workflows/ci.yml, README.md | A fresh clone starts with no .env, serves the main screen, and CI is green |

Run the lanes on separate branches and merge them one at a time. The
language and ledger lane goes first, because everything else calls it.

### How to brief each agent

- Name the sections of this guide it implements and the folders it may
  touch.

- For the language and ledger lane, ask for the worked examples as
  failing tests first, then the code that makes them pass.

- Ask for small commits with clear messages, and read the diff before
  merging.

- Ask it to list every assumption about Hindi words or money rules, so
  you can check them.

- For the provider work, connect Sarvam's docs MCP server to Claude Code
  ([Sarvam
  docs](https://docs.sarvam.ai/api/getting-started/pricing.md)).

An example brief to dictate through Wispr Flow: "Read
docs/ARCHITECTURE.md, the sections on money and on the speech and
language layer. Build only backend/app/language and backend/app/ledger.
Start by writing the worked examples as pytest tests. Don't touch other
folders. Stop when every test passes, and list what you assumed."

## Sources

Pages opened for this guide, checked 27 November 2026:

- [Using the Web Speech API
  (MDN)](https://developer.mozilla.org/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)

- [Sarvam pricing, credits and rate
  limits](https://docs.sarvam.ai/api/getting-started/pricing)

- [Sarvam pricing page, Markdown version (docs MCP
  server)](https://docs.sarvam.ai/api/getting-started/pricing.md)

- [Vosk models](https://alphacephei.com/vosk/models)

- [Wispr Flow API quickstart](https://api-docs.wisprflow.ai/quickstart)

- [Docker: set environment variables (optional env
  files)](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/)

- [Docker: interpolation and the .env
  file](https://docs.docker.com/compose/env-file/)

- [Docker Compose issue on required env
  files](https://github.com/docker/compose/issues/9181)

- [Node.js releases](https://nodejs.org/about/releases/)

- [Render: deploy for free](https://render.com/docs/free)

- [Hugging Face Spaces
  overview](https://huggingface.co/docs/hub/en/spaces-overview)

- Round 2 rules: the hackathon dashboard text you pasted on 27 November.
