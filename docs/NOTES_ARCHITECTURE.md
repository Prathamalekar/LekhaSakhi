# Bolti Bahi: meeting notes with Gemini

Nov 30, 2026 · @pratham

## At a glance

When the meeting closes, Gemini turns everything that was said into a
structured draft of the minutes. The app reads the draft aloud, the
group approves or corrects it by voice, and only then is it saved. Every
rupee in the notes is copied from the ledger by our code; Gemini never
writes a money figure.

| Decision | What we chose | Why |
|----|----|----|
| Gemini drafts, people approve | Notes are saved only after the group says "haan" to the read-back | Minutes are traditionally read aloud and accepted. The same rule as payments. |
| Money comes from the ledger | Attendance, payments, totals and the cash check are filled in by code. Gemini only extracts the talk around the money: decisions, loan requests, problems, action items. | A summary can be slightly off. A rupee figure can't. |
| Structured output only | Gemini must return JSON that matches our schema. Anything else is rejected. | Predictable fields that the screens, export and tests can rely on. |
| Every item points to what was said | Each extracted item carries the ids of the utterances it came from | You can check any line against the transcript, and show who said it. |
| Hindi for people, English for officials | Text fields are Devanagari for the read-back, plus one short English summary | Members hear it in Hindi. Village organisations and banks can read the English. |
| Works without a key | Without GEMINI_API_KEY, the app builds template notes from the ledger and attendance | The judges run it with no keys. The feature still shows something useful. |
| Never blocks the meeting | Notes are drafted after the cash check. Any failure falls back to the template. | A slow or failed API call must not stop the group from finishing. |
| Key stays on the server | Only the server calls Gemini | The browser never sees the key. |

**In scope:** recording discussion during the meeting, the Gemini draft,
checks, voice read-back and approval, correcting one section, saved
versions, export as Markdown and JSON.

**Out of scope here:** Gemini taking part in live conversation during
payment turns, and editing notes after approval (a new version is made
instead).

## Architecture

The path has six steps: capture, store, draft, check, read back, save.
Gemini is only the draft step. Everything before and after it is our own
code, so the feature works the same whichever model drafts.

<img src="notes_media/media/image1.png"
style="width:6in;height:6.33928in"
alt="meeting notes · Gemini path and template path" />

meeting notes · Gemini path and template path

Both paths end in the same read-back, so the group approves notes the
same way whether Gemini drafted them or not.

| Part | Runs in | Job |
|----|----|----|
| Discussion recorder | Browser | A "बातचीत रिकॉर्ड करें" (record discussion) button. Listens continuously in Hindi and sends each finished phrase to the server. |
| Utterance store | Server | Keeps every transcript from the meeting, from payment turns and discussion, with time, speaker if known, and kind. |
| Notes builder | Server | Collects the utterances and the ledger facts, numbers each utterance, and builds the Gemini request. |
| Gemini adapter | Server | One function: send the request, get JSON back. Handles the timeout and retry, and reports "key not set". |
| Checker | Server | Validates the JSON against the schema and cross-checks names, ids and amounts against the database. Overwrites every money field from the ledger. |
| Template builder | Server | Builds notes without Gemini, from the ledger and attendance. Used when there is no key or Gemini fails. |
| Read-back | Browser and server | The server writes a short Devanagari script of the notes. The browser speaks it section by section and listens for haan or nahi. |
| Notes store | Server | Saves each draft and the approved version. An approved version is never edited; a correction makes a new version. |

## Capturing what was said

Notes can only be as good as what was captured. The app keeps two kinds
of speech as text: every payment turn, which it already records, and
open discussion, which the bookkeeper switches on with a button. Audio
is never stored, only the transcripts.

### Three ways speech reaches the notes

1.  **Payment turns.** Each final transcript from a turn is copied into
    the utterance store, with the member already known.

2.  **Discussion.** A "बातचीत रिकॉर्ड करें" button on the member grid turns
    on continuous listening in Hindi. While it is on:

    - A red "recording" banner stays visible, so everyone knows.

    - Interim text is shown live, but only final phrases are stored.

    - Chrome ends long listening sessions on its own, so the app
      restarts listening until the button is turned off.

    - Listening pauses whenever the app speaks, like everywhere else.

    - Optionally, the bookkeeper taps a member's tile while she speaks
      to tag the speaker.

3.  **Closing question.** After the cash check, the app always asks: "आज
    की कोई और बात? जैसे फ़ैसले, नए लोन की माँग, या कोई समस्या?" (Anything else
    today, like decisions, new loan requests or problems?) It then
    listens for up to 60 seconds. This captures some discussion even if
    nobody used the button.

At meeting start, the app says once that discussion may be saved as text
and that audio is not kept.

### What each stored utterance holds

| Field | Example | Notes |
|----|----|----|
| id | u17 | Numbered in order within the meeting. Gemini cites these. |
| meeting_id | 12 |  |
| kind | discussion | payment_turn, discussion or closing_question |
| member_id | 3 (Meena) or empty | Known for payment turns, optional otherwise |
| text | मीना को अगले महीने दो हज़ार का लोन चाहिए बकरी के लिए | The top transcript |
| alternatives | the other guesses | Kept for checking, not sent to Gemini |
| confidence | 0.82 | 0 means unknown |
| spoken_at | 2026-11-30 11:42 India time |  |
| source | browser | browser, server, sarvam, wispr or keypad (vosk in older rows) |

## The notes structure

There are two shapes. Gemini returns only the **draft part**: what was
discussed. Our code adds the **ledger part**: who came and what money
moved. Gemini's schema has no money or attendance fields at all, so it
can't write them even by mistake. Define both as Pydantic models
(NotesDraft and MeetingNotes), and generate the JSON Schema for Gemini
from NotesDraft.

### Draft part (written by Gemini)

| Field | Type | Rules |
|----|----|----|
| decisions | list of { text_hi, text_en, source_ids } | What the group agreed. At most 20. |
| loan_requests | list of { member_name, amount_requested, purpose_hi, status, source_ids } | amount_requested is a whole number or null, exactly as said. status is one of requested, approved_by_group, deferred, rejected. These are requests, not ledger entries. |
| issues | list of { text_hi, raised_by, source_ids } | Problems raised. raised_by is a member name or null. |
| action_items | list of { who, what_hi, due_date, source_ids } | who is a member name, "group" or null. due_date is a date or null. |
| next_meeting | { date, place_hi, source_ids } | Each value may be null |
| summary_en | text | At most 80 words, in English, for officials |
| uncertain | list of { text_hi, reason, source_ids } | Anything Gemini is unsure about goes here instead of being guessed. |

Every source_ids list holds utterance ids such as u17 and must contain
at least one. Every text_hi is Devanagari, at most 200 characters, and
short enough to read aloud.

### Ledger part (filled by our code)

| Field | Comes from |
|----|----|
| meeting_id, group_name, date | The meeting record |
| attendance: present and absent names | The attendance table |
| money_summary: savings, repayments (interest and principal), fines, expected cash, counted cash, difference, number of corrections | Confirmed transactions and the cash check |
| meta: drafted_by (the model id or "template"), schema_version, prompt_version, created_at | The notes builder |

The saved MeetingNotes is the draft part plus the ledger part, with a
status of draft, approved or superseded.

## The Gemini call

One request per meeting, made by the server after the cash check. It
sends the discussion transcripts and the member list, and gets back the
draft part as JSON that matches our schema.

### Library and model

- **Library:** Google's official Python SDK, google-genai ([Gemini
  libraries](https://ai.google.dev/gemini-api/docs/libraries)).

- **Model:** read from GEMINI_MODEL. Google's models page recommends 3.5
  Flash-Lite or 3.8 Flash for new projects ([Gemini
  models](https://ai.google.dev/gemini-api/docs/models)). Default to
  gemini-3.8-flash for better Hindi understanding, and try
  gemini-3.5-flash-lite as the cheaper option. Model ids change often,
  so check that page before you start.

### Structured output

- Ask for JSON output with a JSON Schema generated from the NotesDraft
  Pydantic model. The Google SDKs support defining schemas with Pydantic
  ([structured
  output](https://ai.google.dev/gemini-api/docs/structured-output)).

- The exact config field names differ between SDKs and versions, so copy
  the current Python example from that page rather than guessing.

- Gemini promises valid JSON that matches the schema, with fields in
  schema order. It does not promise the values are correct, so our
  checker still validates everything ([structured
  output](https://ai.google.dev/gemini-api/docs/structured-output)).

- Only part of JSON Schema is supported, unsupported keywords are
  ignored, and very large or deeply nested schemas may be rejected. Keep
  NotesDraft flat: one level of objects inside lists, using only type,
  enum, required, items, maxItems and description.

> **Implementation note (30 Nov 2026):** the JSON Schema sent to Gemini has no `maxItems`.
> Gemini 3.5 Flash-Lite rejected it with "The specified schema produces a constraint that has too many
> states for serving". The 20-item limit is enforced by the checker instead. When the main model is
> overloaded (503) or rate-limited (429), the client tries `GEMINI_FALLBACK_MODEL`
> (default `gemini-3.5-flash-lite`) before falling back to template notes.

### What goes into the request

1.  **Meeting facts:** group name, meeting date, and every member's
    Roman and Devanagari name and aliases, marked present or absent.

2.  **Numbered discussion:** only utterances of kind discussion or
    closing_question, one per line, for example u17 \[discussion\]
    (Meena): मीना को अगले महीने दो हज़ार का लोन चाहिए.

3.  **Payment turns are not sent.** The ledger already has them, and
    leaving them out stops Gemini from turning payments into
    "decisions".

### System instruction (paste as is, version notes-v1)

> You turn the discussion from one women's self-help group (SHG) meeting
> in rural India into structured minutes. The input is numbered
> transcripts (u1, u2 and so on) produced by speech recognition in
> Hindi, Hinglish or a dialect. They may contain recognition errors.

1.  Use only what is in the transcripts. Never invent decisions, names,
    amounts or dates.

2.  Do not report savings, repayments, interest, fines, balances,
    attendance or cash totals. They are handled elsewhere. Ignore any
    payment you see.

3.  Every item must list the utterance ids it came from in source_ids.

4.  Use member names exactly as in the member list. If you can't tell
    who is meant, use null.

5.  A loan request is not a loan. Record amount_requested as the whole
    number of rupees that was said, or null if no amount was said. Use
    approved_by_group only if the transcripts clearly show the group
    agreed.

6.  Write each text_hi as one short, simple sentence in Devanagari Hindi
    that can be read aloud. Write summary_en in plain English, at most
    80 words.

7.  Work out dates such as "agle mahine ki 5 tareekh" from the meeting
    date. If you are not sure, put the item in uncertain.

8.  If anything is unclear, put it in uncertain with a short reason
    instead of guessing.

9.  If nothing fits a list, return an empty list.

### Settings

- **Timeout:** 30 seconds. While waiting, the app says "नोट्स तैयार हो रहे
  हैं" (the notes are being prepared).

- **Retry:** once, after 2 seconds, on a timeout, a rate-limit error or
  a server error. Then use the template fallback.

- **Sampling:** keep the model's defaults. If the model has a thinking
  setting, use the lowest level that still passes the golden tests.

- **Size:** a normal meeting is a few hundred short lines, far inside
  the context window. Above 2,000 utterances, send the most recent 2,000
  and record a warning in uncertain.

- **Versioning:** store the prompt version (notes-v1) and the model id
  with every draft, so drafts can be compared later.

## Checking the draft

The checker treats Gemini's reply like any other untrusted input. Each
item must be traceable to what was said, use real member names, and
carry no money facts. Anything doubtful moves to uncertain rather than
being dropped silently, so the group hears it during read-back.

| Check | Rule | If it fails |
|----|----|----|
| Shape | The reply parses into the NotesDraft model | Retry once, then use the template |
| Sources exist | Every source_ids entry is an id we actually sent | Remove the bad ids. An item left with none is dropped and logged. |
| Names | member_name, raised_by and who match a member's Roman name, Devanagari name or alias. They are then stored as that member's id. | Set to null and add an uncertain entry: "name not recognised" |
| Amounts are grounded | Each amount_requested is a whole number from 1 to 1,00,000, and our own number parser finds that amount in at least one cited utterance | Move the item to uncertain: "amount not found in what was said" |
| Dates | A real date, not before the meeting, within 6 months after it | Move to uncertain |
| No money facts | Our amount parser finds no savings, repayment, fine or balance statement in any text_hi, text_en or summary_en | Remove that item and log it. Money appears only in the ledger part. |
| Readable Hindi | text_hi is mostly Devanagari, at most 200 characters, with no Markdown or emoji | Trim or strip it. If it is unusable, move it to uncertain. |
| Limits | At most 20 items per list, and summary_en at most 80 words | Keep the first 20, and cut the summary at a sentence boundary |

After the checks, merge in the ledger part (attendance, money summary,
meta) from our own code. Save the raw Gemini reply and every check
result to the event history, so any line in the notes can be traced
back.

## Reading the notes back for approval

The app reads the notes aloud one section at a time and skips empty
sections. The group approves each with "haan", or fixes one item.
Nothing is saved as approved until the final "haan". Amounts are spoken
as whole Hindi words by voice/readback.py, exactly like the ledger
read-back.

| Step | App says (Devanagari) | Listens for | Then |
|----|----|----|----|
| Start | "आज की बैठक के नोट्स सुनिए। हर हिस्से के बाद हाँ या नहीं बोलिए।" | Nothing | Money summary |
| Money summary (from the ledger) | "आज कुल बचत X रुपये, किस्त Y रुपये। नकद का हिसाब मिल गया।" | Nothing | Read for information only, because every entry was already confirmed |
| Each section (decisions, loan requests, issues, action items, next meeting) | The heading, then numbered items: "फ़ैसले: एक, ... दो, ..." ending with "सही है?" | Yes or no, 5 seconds | Yes approves the section. No asks which item. |
| Which item | "कौन सी बात गलत है? नंबर बोलिए।" | An item number, 5 seconds | Asks: remove or correct |
| Remove or correct | "हटा दें या सही करें?" | हटाओ (remove) or सही करो (correct) | Remove drops the item. Correct listens for one new sentence. |
| Correct an item | "सही बात बोलिए।" | A sentence, 10 seconds | The member's words replace text_hi, the item is marked edited_by_group, and the section is read again. Gemini is not called again. |
| Unclear items | "ये बातें साफ़ नहीं थीं: ... इन्हें नोट्स में रखें?" | Yes or no | Yes keeps them under "to check". No removes them. |
| Final approval | "पूरे नोट्स सेव करें?" | Yes or no | Yes saves the notes as approved, with a chime. No keeps them as a draft the bookkeeper can reopen. |

On screen, the notes appear as cards, with the section being read
highlighted. Haan, Nahi and Skip buttons work as well as voice. Any
member present can say "haan". The bookkeeper's tap works the same way,
in case voices overlap.

## Storage and API

The feature adds two tables and nine endpoints. It reuses the existing
event history for its audit trail. Every notes item gets a stable id
when the draft is saved (d1, l1, i1, a1, and so on), so corrections can
point at it.

### New tables

| Table | Fields |
|----|----|
| utterance | id, meeting_id, seq (the u-number), kind (payment_turn, discussion, closing_question), member_id, text, alternatives, confidence, spoken_at, source |
| meeting_notes | id, meeting_id, version, status (draft, approved, superseded), drafted_by (model id or template), prompt_version, schema_version, notes_json (the full MeetingNotes), created_at, approved_at |

New event kinds: notes_requested, notes_drafted, notes_check_failed,
notes_section_approved, notes_item_corrected, notes_approved.

### New endpoints

| Endpoint | Takes | Returns |
|----|----|----|
| POST /api/meetings/{id}/utterances | kind, member id (optional), text, alternatives, confidence, source | The new utterance id, such as u17 |
| GET /api/meetings/{id}/utterances | Nothing | The meeting transcript, for checking and debugging |
| POST /api/meetings/{id}/notes/draft | Optional force to redraft | The draft notes, who drafted them (model or template) and any warnings. Returns the existing draft if nothing new was said. |
| GET /api/meetings/{id}/notes | Nothing | The latest version and its status |
| GET /api/meetings/{id}/notes/readback | Nothing | The read-back script: per section, the Devanagari to speak, the Roman to show, and its items |
| POST /api/meetings/{id}/notes/sections/{key}/approve | Nothing | The section marked approved |
| POST /api/meetings/{id}/notes/items/{item_id}/correct | Remove, or replace with new text_hi | The updated section, read to speak again |
| POST /api/meetings/{id}/notes/approve | Nothing | Notes saved as approved. Earlier versions are marked superseded. |
| GET /api/meetings/{id}/notes/export | Format: md or json | The notes file |

GET /api/config also reports Gemini as ready, key not set, or error, and
the Settings screen shows it.

## Without a key, or when Gemini fails

Every failure ends in template notes, built by our code alone. They go
through the same read-back and approval, so the meeting always closes
with approved minutes.

### What the template notes contain

- Attendance, the money summary and the cash check result, from the
  ledger.

- Corrections made during the meeting, from the event history.

- Two simple rule-based finds using the existing language code: a next
  meeting date ("अगली बैठक ...") and loan requests (a member name, an
  amount, and "लोन चाहिए" or "लोन की माँग").

- Every discussion line, unsummarised, under "बातचीत" (discussion), so
  nothing said is lost.

### What happens in each case

| Situation | What the app does |
|----|----|
| No GEMINI_API_KEY | Template notes. Settings shows "Gemini: key not set". drafted_by is template. |
| Key rejected | Template notes. Settings shows "Gemini: key rejected". |
| Timeout, rate limit or server error | Retry once after 2 seconds, then template notes. The app says "नोट्स साधारण तरीके से बनाए गए" (notes made the simple way). |
| Reply isn't valid JSON or fails the schema | Retry once, then template notes |
| Reply blocked by the model's safety filters | Template notes, with the reason logged |
| No discussion captured | Gemini isn't called. Template notes say "कोई बातचीत रिकॉर्ड नहीं हुई" (no discussion was recorded). |
| No internet | Template notes now. Later, the bookkeeper can redraft with force. The new draft becomes a new version and needs the group's approval again. |

## Privacy and cost

Use a free-tier key only with invented demo data. Google's pricing page
says free-tier content is used to improve its products and paid-tier
content is not ([Gemini
pricing](https://ai.google.dev/gemini-api/docs/pricing)). Real SHG
meetings need a paid-tier key, and the README should say so.

**What is sent to Gemini:** the discussion lines, the member names, the
group name and the meeting date. **Never sent:** audio, balances,
payments, phone numbers or account details.

**Consent:** the app announces at meeting start that discussion may be
saved as text, and the red banner shows whenever it is listening. Notes
live in our own database, and "Reset demo" deletes them.

**Cost per meeting (estimate):** about 7,000 tokens in (around 300 short
lines plus instructions) and 1,000 out.

| Model price used | Input per million tokens | Output per million tokens | One meeting |
|----|----|----|----|
| Gemini 3.5 Flash | \$1.50 | \$9.00 | About 2 US cents (about ₹1.70) |
| Gemini 3.1 Flash-Lite | \$0.25 | \$1.50 | About 0.3 US cents (about ₹0.30) |

Prices are from [Google's pricing
page](https://ai.google.dev/gemini-api/docs/pricing), which doesn't yet
list 3.8 Flash or 3.5 Flash-Lite, so these are the nearest listed
models. Thinking tokens count as output and can raise the cost; the
golden tests show the real figure. The rupee amounts assume about ₹85 to
the dollar.

## Files to add, and settings

All the server logic lives in a new backend/app/notes/ folder, so it can
be built and tested without touching the payment flow.

backend/app/\
├── notes/\
│ ├── schema.py NotesDraft and MeetingNotes models, JSON Schema for
Gemini\
│ ├── prompt.py system instruction (notes-v1) and the request builder\
│ ├── gemini_client.py the only file that talks to Gemini: timeout,
retry, key status\
│ ├── checker.py every check from the checking section\
│ ├── template.py notes without Gemini\
│ ├── builder.py collect, call, check, merge, save\
│ └── readback.py the Devanagari read-back script, section by section\
├── routes/\
│ ├── utterances.py\
│ └── notes.py\
├── models.py + utterance and meeting_notes tables\
└── voice/lang/hi/phrases.json + every notes sentence from the read-back
table\
\
backend/tests/notes/\
├── fixtures/meetings/ golden meetings: transcript in, expected notes
out\
├── test_schema.py, test_checker.py, test_template.py,\
├── test_builder.py Gemini replaced by a fake that returns stored
replies\
├── test_readback.py\
└── test_gemini_live.py real call, runs only when GEMINI_API_KEY is set\
\
frontend/src/\
├── voice/discussionRecorder.ts continuous listening, auto-restart,
pauses while speaking\
├── flow/ + notes states: drafting, reading, approving, correcting\
├── screens/NotesScreen.tsx note cards with the section being read
highlighted\
└── components/RecordingBanner.tsx, NoteCard.tsx

Add google-genai to requirements.txt, with its version pinned.

### Settings

| Variable | Default | What it does |
|----|----|----|
| GEMINI_API_KEY | empty | Turns Gemini drafting on. Empty means template notes. |
| GEMINI_MODEL | gemini-3.8-flash | Which model drafts |
| NOTES_TIMEOUT_SECONDS | 30 | How long to wait for Gemini |
| NOTES_MAX_UTTERANCES | 2000 | The most lines sent in one request |

In docker-compose.yml, write each one with an empty or default value,
for example \${GEMINI_API_KEY:-}, just like the other keys. Add the same
four lines to .env.example with empty values. Never put a real key in
either file.

## Tests that prove it works

Most tests replace Gemini with a fake that returns stored replies, so CI
runs fast, free and with no key. One optional test calls the real
Gemini, and runs only when a key is set.

### A golden meeting (write 3 to 5 like this)

Meeting date 30 November 2026. Discussion:

- u1: मीना को अगले महीने दो हज़ार का लोन चाहिए बकरी के लिए

- u2: हाँ सब सहमत हैं, मीना को लोन दे देंगे

- u3: अगली बैठक पाँच तारीख को पंचायत भवन में

- u4: हैंडपंप खराब है, सरपंच जी से बात करनी है

- u5: रेखा सरपंच जी से बात करेगी

Expected notes:

- **Loan request:** Meena, ₹2,000, for a goat, approved by the group,
  from u1 and u2.

- **Next meeting:** 5 December 2026 at the panchayat bhawan, from u3.

- **Issue:** the hand pump is broken, from u4.

- **Action item:** Rekha will talk to the sarpanch, from u4 and u5.

Compare the key fields (names, amounts, dates, statuses, source ids),
not the exact Hindi wording.

### Test list

| Test | It proves |
|----|----|
| Schema | The generated JSON Schema stays flat and uses only supported keywords |
| Checker: made-up source id | The id is removed, and an item left with none is dropped |
| Checker: unknown name | The name becomes null and an "uncertain" entry is added |
| Checker: amount not said | The item moves to "uncertain" |
| Checker: payment in the text | The item is removed, so money only comes from the ledger |
| Checker: bad date | The item moves to "uncertain" |
| Template | With no key, the notes include attendance, money, corrections and every discussion line |
| Builder with fake Gemini | A good reply merges with the ledger. A broken reply retries and then falls back. A timeout falls back. |
| Read-back | The script is Devanagari only, says amounts as words, and skips empty sections |
| API flow | Record utterances, draft, read back, approve sections, correct one item, final approval, export |
| Start with no key | /api/config says "key not set" and drafting gives template notes. CI already starts with no keys. |
| Live Gemini (optional) | The golden meetings give the expected key fields with the real model |

**Done when** every test except the live one passes in CI, and the live
test passes on your machine with your key.

## Briefs for your Claude Code agents

Export this doc as Markdown to docs/NOTES_ARCHITECTURE.md, and add three
rules to CLAUDE.md:

1.  Gemini never writes money or attendance. Those come only from the
    ledger.

2.  Nothing in the notes is approved until the group says "haan" to the
    read-back.

3.  With no GEMINI_API_KEY, everything still works using template notes.

Then run three agents. Agent 1 goes first, because the other two call
its code.

**Agent 1: the notes engine (server)**

> Read docs/NOTES_ARCHITECTURE.md, the sections on the notes structure,
> the Gemini call, checking the draft, the fallback, and tests. Build
> backend/app/notes/ only: schema.py, prompt.py, gemini_client.py,
> checker.py, template.py, builder.py and readback.py, using the
> google-genai SDK with structured output from the NotesDraft Pydantic
> model. Copy the current Python structured-output example from Google's
> docs rather than guessing config names. Write the golden meetings and
> the tests first, with a fake Gemini client, then the code. Reuse our
> existing language code for numbers and names. Stop when every test
> except the live one passes, and list your assumptions.

**Agent 2: storage and API (server)**

> Read docs/NOTES_ARCHITECTURE.md, the sections on capturing speech and
> on storage and the API. Add the utterance and meeting_notes tables,
> routes/utterances.py and routes/notes.py with the nine endpoints, the
> notes sentences in voice/lang/hi/phrases.json, and Gemini status in /api/config.
> Add GEMINI_API_KEY, GEMINI_MODEL, NOTES_TIMEOUT_SECONDS and
> NOTES_MAX_UTTERANCES to docker-compose.yml with empty or default
> values, and to .env.example. Write an API test for the whole notes
> flow. CI must still pass with no keys.

**Agent 3: recording and read-back (frontend)**

> Read docs/NOTES_ARCHITECTURE.md, the sections on capturing speech and
> on reading the notes back. Build voice/discussionRecorder.ts
> (continuous hi-IN listening, auto-restart, pauses while the app
> speaks, posts each final phrase), the recording banner, the closing
> question after the cash check, and NotesScreen with note cards. Add
> the notes states to the flow machine: drafting, reading each section,
> approving, correcting an item, final approval. Voice and buttons must
> both work. Add flow tests for approve, correct and remove.

**When all three are merged:** run a full meeting by voice with your key
set, approve the notes, and export them. Then remove the key, restart,
and check that you get template notes and that Settings says "key not
set".

## Sources

Pages opened for this doc, checked 30 November 2026:

- [Gemini API: structured
  output](https://ai.google.dev/gemini-api/docs/structured-output)

- [Gemini API: models](https://ai.google.dev/gemini-api/docs/models)

- [Gemini API: pricing](https://ai.google.dev/gemini-api/docs/pricing)

- [Gemini API:
  libraries](https://ai.google.dev/gemini-api/docs/libraries)
