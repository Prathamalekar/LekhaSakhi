# Lekha Sakhi

A voice-first bookkeeping app for women's self-help groups (SHGs) in India: React, Vite and
TypeScript in `frontend/`, FastAPI (Python) in `backend/`, PostgreSQL behind Alembic migrations.

**Source of truth: [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md).** Read its summary, the
"Conventions for every module" list and the function table of the module you are working on
before you change anything. Build in the order of its "Build order" table, one stage at a time.

**Prototype phase (since 2026-12-11): [docs/PROTOTYPE_PLAN.md](docs/PROTOTYPE_PLAN.md).** Hosted APIs stand in
for our own servers (Google Cloud Vision, Twilio, Razorpay, Sarvam, Gemini), each behind one server function;
India-only hosting (rule 6) comes back before a real pilot. A new setting goes in settings.py, docker-compose.yml,
.env.example and that plan together.

docs/ARCHITECTURE.md describes the hackathon version; read it only to understand older code.
Where it disagrees with the spec, the spec wins. The meeting-notes pipeline is still described in
docs/NOTES_ARCHITECTURE.md: read it before touching `backend/app/notes` or the notes screens.

## The six rules

1. **Voice first.** Every action can be spoken, and every number is read back in her language
   before it counts. Nothing is saved until she says "haan".
2. **The AI proposes, the women decide.** No AI output moves money. Fixed rules check it and
   office bearers approve it. Money is whole rupees as integers, and Gemini never writes money
   or attendance.
3. **No single person moves money.** Loans, withdrawals and corrections need a quorum of office
   bearers, signed on their own phones.
4. **Offline first.** A meeting runs fully without internet and syncs later without double entries.
5. **LokOS-shaped from day one.** Profiles, meetings and transactions use LokOS's structure and names.
6. **Private by default.** Her balance is spoken only to her, no Aadhaar numbers are stored, and
   data stays in India.

## Conventions (from the spec)

- **Money:** whole rupees as `int`, checked by `app.core.money.rupees`. No floats in the money path.
- **Ids:** ULIDs from `app.core.ids.new_id`, stored as 26-character text.
- **Time:** `app.core.time.now()` and `today()`; every stored time is timezone-aware.
- **Errors:** raise `ApiError`, or `fail(code, phrase_key, status)` so the app can say the reason aloud.
  In a guard that rules out None (`if x is None: ...` with `x` used after it), write
  `raise api_error(...)`: static analysis can't see that `fail()` never returns.
- **Speech:** every spoken line comes from a phrase file through `app.core.phrases.say`, in Devanagari.
- **Data access:** every request runs as the current person (`app.identity.current_person`)
  with row-level security limited to their groups by `app.core.database.scope_for`.
- **Writes:** each write request leaves an append-only audit row (`app.core.audit`). Never log
  amounts together with names.
- **Schema changes:** only through a new Alembic migration in `backend/migrations/versions/`.
- **Dependencies:** none new without a reason; pin every version in package-lock.json, and in the
  backend's `requirements*.in`. The `.txt` files are generated from them with hashes (each file's header
  has the command; run it in `python:3.12-slim` with pip-tools 7.7.0), and every install uses
  `pip install --require-hashes --only-binary :all:` and `npm ci --ignore-scripts`.
- **Secrets:** from the environment or OpenBao, never from the repo. Only `.env.example` (empty
  values) goes in git. The app must start with no keys: a missing key shows "key not set".
- **One command:** `docker compose up --build` from a fresh clone, with no `.env`, must serve the
  main screen at http://localhost:8080.

## Module boundaries

The server is becoming one Python package per module under `backend/app/`. Each module owns its
models, functions, tests and router, and other modules call its functions, never its tables.

| Module | Owns | State |
| --- | --- | --- |
| `core/` | settings, ids, time, money, hashing, errors, phrases, database and scope, audit, safe retries (`Idempotency-Key`), response shapes | Built (Foundation) |
| `identity/` | people, roles, passkeys and signatures (the Android app's origin and `/.well-known/assetlinks.json` from `ANDROID_CERT_FINGERPRINTS`); phones, enrolment codes that bind a new phone (`python -m app.identity.enrolment` makes the first, and a VO's people with `--vo-name`/`--vo`, `--role`, `--link-shg`) and sign-in tokens; consent; voice-line PINs; voice match; Aadhaar check; lost-phone recovery; the current person | Built (`DEV_SIGN_IN` is off by default; docker-compose turns it on locally, where the dev user answers without a token, and it is refused on any site but localhost) |
| `ledger/` | double-entry books with a hash chain; the full chart of accounts; balances and positions on a date; cash book, bank book, loan ledger, general ledger; trial balance, receipts and payments, income and expenditure, balance sheet; seals and the daily fingerprint; closed periods; share-out; settlement; rebuild | Built (API only) |
| `loans/` | products; requests (read back, "haan"), appraisal, the group's decision; disbursement as a proposal; schedules (declining or flat, moratorium) by version; the repayment split (overdue, then interest, then principal) and overdue buckets, replayed from the journal; reschedule, close, write-off; group loans from VO, CLF or bank, their dues and repayment; cash credit; subvention estimate; Micro Credit Plan | Built (API only; repayment capacity from her income diary, with her `income_for_loans` consent: the instalment as a share of her income, never the income, against `rules.yaml` `repayment_capacity`) |
| `registry/` | SHG, VO and CLF profiles with versions, LokOS codes, members and name variants, bylaws by date, bank accounts, LGD places, federation links, member directory, cut-off sheet import; profile versions and `resolve_conflict` (`profile_versions`: each change a new version with its history in `member_change`; an edit from an older `base_version` that clashes on a field is held in `profile_conflict` for a person to choose, the rest saved; money never merges: a phone's clashing money event is refused and flagged by `trust.scan_sync_health`) | Built (console screens: the conflicts card in Sadasya; `screens/console/GroupProfile.tsx` for the profile, bylaws, bank accounts and the VO link; `Cutoff.tsx` for the cut-off sheet) |
| `approvals/` | proposals; the rules table with each group's bylaws (large-loan limit; a large loan to an office bearer needs the others who may sign, never fewer than a loan's two; `MEETING_OPEN_SIGNATURES`, 1 only for a demonstration, lowers the opening's three), her own consent and resolutions; signatures, online or made offline and carried by QR (`add_offline_signature`: the request event's hash, a nonce good once, at most 72 hours old); a reason for every no; status for every phone involved; the executor (row-locked, exactly once); `expire_old` (run by the worker); pause and resume; "kyun?" | Built |
| `bank/` | bank transactions (deposits, charges and interest on "haan"; withdrawals and transfers as proposals); passbook scan (our own OCR server, then a date and amount parser; each row read back); statement import (CSV; Account Aggregator later, only through a licensed partner); reconcile (matched, unmatched, the reconciliation statement with cheque type and status); balance check; tasks for the treasurer; UPI request link and credit match (her "haan") | Built (console: `screens/console/BankTools.tsx` for passbook photo, statement, reconciliation and LokOS files; her `screens/me/PayUpi.tsx` for UPI, with the read-back of a matched credit before her "haan"; OCR needs `OCR_SERVER_URL` or Google Vision) |
| `meetings/` | calendar from the bylaws, opening quorum, attendance with reasons, agenda and dues, turns (one per device, paid through another member, corrected after "haan"), group transactions, cash count, close, seal, practice meetings | Built (online only; no new screens yet) |
| `integrations/` | `lokos/`: the field map (`mapping.yaml`, every column's LokOS label and source) and the LokOS workbooks: cut-off (members' savings by type and running loans, the SHG's balances, on a date), one meeting (LokOS's four menus), profiles | Built for exports (API only; account numbers masked; no push, pull or nightly compare until a state grants LokOS access) |
| `sync/` | a phone's signed, hash-chained events (`accept_events`: each runs its online twin's access rule and service function, in a savepoint; refusals come back as data), the change feed (`change`, numbered at commit), `changes_since`, `device_snapshot`; the meeting lock; `relay_events` (`POST /groups/{group_id}/sync/relay`): the meeting phone's events carried by QR to someone who sees the books, each checked against that phone's key and run as its owner | Built (API only). The server referee (`meetings.referee`) re-reads a synced turn's words and marks a mismatch for the bookkeeper (`GET /api/rechecks`); the phone's amounts stand |
| `trust/` | "Hisaab jaanchiye": re-check chain, seals and signatures; `scan_anomalies` and `scan_sync_health` (flags once per group, rule and subject, ids and numbers only, cleared by a person with a note); disputes (settled in an open meeting: a correction proposal or an explanation, read aloud); `data_request` (access, correction and nominee after her "haan"; erasure only after she left and was settled, as a `data_erasure` proposal of two office bearers; money records stay); `publish_daily_fingerprint` (to `FINGERPRINT_LOG_URL`, hashes only); `incident` (`python -m app.trust.incident`, the operator only) | Built (API only; she may send her own dispute to her VO, `escalate_dispute`, and the VO's advice comes back to her; the SHG still settles it in its meeting) |
| `jobs/` | the worker, `python -m app.jobs` (`worker` in docker-compose): each job once per slot (`job_run`); expire proposals, the hourly anomaly scan and sync health check, the nightly chain check and fingerprint, reminders hourly (`plan_reminders`, at each member's hour) and sending queued messages every minute | Built (LokOS jobs for LokOS access, reports for reports; backups and their restore test are the hosting's) |
| `voice/` | listen, speak, dictate; language packs (`lang/<code>/` phrases, lexicon, voices); parsing numbers, amounts, names and intents (`parse/`); read-back and number words; `llm_extract` (Gemini drafts, read back); `route_intent` (her voice home: Gemini picks a screen, never an amount); provider adapters (own speech server, Sarvam, Wispr Flow, Gemini); her language per request (`X-Language`, `app.core.language`: a missing phrase is said in Hindi); `python -m app.voice.translate --to mr` (Sarvam, marked machine-made until checked) | Built (API only; Marathi is machine-translated, 24 lines still in Hindi, until a Marathi speaker fills `checked_by`; in Marathi the parser hears her yes and no, amounts still in Hindi; no Bhashini yet) |
| `notify/` | messages to her own phone (`notify_message`: ids and a status, never the words): a WhatsApp receipt queued by her turn's "haan" and reminders the day before a planned meeting or an instalment due (`plan_reminders`: at her hour, one per need), both with her `whatsapp_receipts` consent, sent by the worker's `send_messages`, never from 21:00 to 08:00; her choices (`set_preferences`: written, voice note or none, language, hour; said aloud, kept after "haan"); a voice note is WhatsApp audio Twilio fetches from `PUBLIC_URL` with a one-off token (`routes/notify_media.py`, the one route without sign-in), spoken from the books when fetched; her balance by phone call (`POST /members/{id}/balance-call`). Twilio in the prototype | Built (her choices on her Settings screen and the console's WhatsApp card, `screens/shared/MessageChoices.tsx`) |
| `reports/` | PDFs made on request, never stored: her passbook (and its spoken summary), a meeting's minutes (attendance, amounts, decisions with signatures, cash, seal), the year-end accounts, the month's report (`monthly_report`, the ledger's own totals; also as figures), the audit pack (books check, trial balance, statements, every account, seals, correction log) and the bank linkage pack (profile, resolution to sign, Micro Credit Plan, statements, scorecard, member names without balances); `grading_scorecard` (the bank's grading items from `planner/rules.yaml` `bank_grading`, an estimate, with what to fix first); each PDF ends with the chain head. Data, then HTML (`layout`, every value escaped), then `render_pdf` (WeasyPrint; the image installs Pango and Noto fonts; without Pango the routes answer `pdf_not_running`) | Built |
| `planner/` | her goals (draft, read back, kept after "haan"; a change is a new version; progress is her voluntary savings oldest goal first, `goal_plan` per meeting from the bylaws' calendar), schemes from one checked YAML file each (`schemes/`, format in docs/PROTOTYPE_PLAN.md 3.3: `match_schemes`, `premium_calendar`, `record_enrolment`, `explain_sip`, `refer`: where to go, what to take and what to say there, with the scheme's official page; `refresh_rates`: small savings rates by quarter from `planner/rates.yaml`, shown only inside their quarter and after a person checked them, else "ask the bank"), `loan_readiness` and `fund_readiness` (Panchasutra) from the dated `rules.yaml` | Built (goals and the diary are hers alone: access.py's OWN rule; scheme files wait for a person's `checked_by`) |
| `livelihoods/` | her activities, her income and cost diary (draft, "haan"), `income_summary`, `lakhpati_progress`, `monthly_net` (for the loan check); `livelihood_plan` (steps from Gemini, which sees only her kind of work and her words, each step checked: Devanagari, no money words, no number she did not say; else the checked template; with the loan her bylaws allow and insurance she has not joined; kept after "haan"); `aajeevika_export` (her diary by month and activity as CSV, with her `share_with_lokos` consent) | Built (her plan and the Aajeevika file on her Income screen, `screens/me/LivelihoodPlan.tsx`) |
| `federation/` | `vo_dashboard`, `clf_dashboard` and `raise_alert` (each group under it in totals, read through `scope.federation_session`: the VO and the groups under it, opened only after the route's rule passed in the VO; never a member's name or balance), the seal inbox (`receive_seal`: `trust.check_books` per SHG), CIF (`request_cif` by the SHG; `approve_cif` a `cif_loan` proposal the VO's office bearers sign, no meeting needed; `disburse_cif` its executor, out of the VO's bank into `lent:<shg>`; `collect_cif` read back, posted after the VO's "haan") | Built (also the disputes members sent it and its advice, `escalated_to` and `advise`; CIF instalments and what is late, `cif_dues`; each SHG's grade from `reports.scorecard`. Linking from the app (`federation.linking`): the VO's people make a one-time 8-digit code (hashed, 48 hours, wrong tries wear codes out), the SHG's people manager enters it, hears the read-back and links after "haan"; the code is read with the system scope only after the SHG side's rule passed. The operator's `--link-shg` still works) |
| `help/` | `help_here` (each screen's spoken help, "madad"), `lesson` (short spoken lessons with a picture and example numbers: haan, interest, approval, QR, the seal, the books check), `whats_new` (notes newer than the version her phone last played); every line from the phrase files, copied to the phone to say offline | Built (API only) |
| `notes/`, `assistant/` | meeting notes (signed through the seal, which covers the approved notes' hash; `notes_in_language`: the read-back's items in her language through Sarvam, kept in memory, the stored notes untouched) and Ask Sakhi: `assistant/sakhi.py` is the sandboxed Gemini harness (a few rounds of function calls over `sakhi_tools.py`'s registry; each tool checks her role, reads run in a rolled-back savepoint, drafts need an amount she said, every number in the answer must come from the tools), `POST /sakhi/ask` | Kept; the assistant only drafts proposals and drafts kept after her "haan" |
| `routes/` | thin HTTP layer over the modules; `access.py` holds one role rule per route (a route with no rule is refused, and a test fails) | Served under `/api/v1` (the contract, each operation `<module>_<function>`; the web app calls only this) and, unlisted, `/api` (the server's tests) |
| `models.py` | today's transaction, event, utterance and notes tables (group and member moved to `registry/`, meeting and attendance to `meetings/`) | Splits by module later |

Money moves only through `approvals` executors that post to `ledger`; nothing else writes postings
except a confirmed turn, group money coming in after its "haan" (`meetings.group_transactions` and
a group loan received, `loans.record_group_borrowing`; money going out is a proposal), a bank
deposit from the cash box, bank interest, the bank's own charges and a member's UPI payment after
her "haan" (`bank`; a bank withdrawal or transfer is a proposal), opening balances (refused after a group's first seal) and a year
close's transfer of income less expenses to surplus (`ledger.close_period`). Nothing posts inside a
closed period, and a sealed entry is reversed only with an approval. A member's loans share her
one `loan:<member>` account; `loans` says which loan each rupee belongs to. The primary bank
account's money is the books' `bank`; every other bank account has its own `bank:<id>`. A phone's
synced event moves money only by calling the same service function as its online route, with the
same rules. A VO's CIF moves only its own books (`federation.cif`); the SHG records the same money with its own "haan".
Frontend code lives in `frontend/src`: `app/` (start and mode), `i18n/` (what screens show: English by default, Hindi at a tap of the header's switch; `t('Roman text', ...values)` looks the text up in `i18n/<code>.json`, `{0}` filled from the values, a missing text shown as written; a new language is one JSON file, e.g. `mr.json`; spoken lines still come from the phrase files), `api/` (the one `fetch`, typed from the
contract), `store/` (the only door to the server: screens import data and types from here; `store/intentModel.ts` is her voice home's offline model, multilingual MiniLM downloaded once with each file's hash checked, and `store/route.ts` decides: Gemini online, then `flow/route.ts`'s keyword rules and the model; `store/sakhi.ts` is the one Sakhi button's (`components/SakhiButton`, mounted once in `app/App.tsx` on every screen): the server's agent online, the phone's own rules and model offline, and "… kholo" goes through `voice/sakhiBus` to whichever app shows that place; a meeting step said in one sentence
(`flow/voiceMeeting.meetingCommand`: the haazri, a member's loan request, the group's money, a turn, starting the meeting) is
recognised on the phone and never sent to Gemini: GroupApp opens the meeting if needed, takes the haazri first, then opens the
step with her sentence, which that screen reads back for her "haan"), `flow/`
(pure machines; hooks get store functions passed in), `voice/`, `screens/{meeting,console,me,shared}/`,
`components/`, `offline/` (the meeting phone's signed event log, outbox and change feed: the shared group phone, or her own
phone when her role runs meetings (`app/mode.keepsMeetingLog`; the CRP may run them too); its canonical JSON
is checked against the server's by `offline/canonical.fixtures.json`; the stored events are the chain's head, and a flush changes only the outbox's retry fields; on the phone it lives in SQLCipher through
`offline/sqlStorage.ts`), `native/` (the device key, which signs only `lekhasakhi:device:` and
`lekhasakhi:event:`, the secure store, the database, the QR scanner and passkeys, over our own Java plugins;
approvals by QR with no network are `store/offlineApproval.ts`, frames in `offline/qrFrames.ts`; data by QR is `offline/transfer.ts` and `store/transfer.ts`: the admin's screen shows a one-time ECDH key, the meeting phone shows its events encrypted for it (AES-GCM), the admin keeps a CSV (`flow/transferCsv.ts`) and relays them once online; console `screens/console/QrTransfer.tsx`, browser camera `components/QrCamera.tsx` with jsQR) and `testing/` (test-only,
such as a software passkey and Node's SQLite).
The Android app is `frontend/android` (Capacitor; plugins in `app/src/main/java/in/onera/lekhasakhi/plugins`):
`npm run android:sync`, then `cd android && ./gradlew assembleDebug` with `JAVA_HOME` set to Android Studio's
`jbr`; `./gradlew connectedDebugAndroidTest` runs the native tests on a phone plugged in by USB
(docs/ANDROID_APP.md section 6.1). Its page runs at `https://localhost`, which the server allows (`APP_ORIGINS`).
`src/architecture.test.ts` fails if a screen imports `api/` or anything but `api/client.ts` calls `fetch`.
`frontend/scripts/live-sync.sh` runs an offline meeting against a scratch server (needs the dev database).
The API contract is `frontend/src/api/openapi.json`, with `api/schema.d.ts` generated from it. When a
route changes, run `cd backend && python -m app.contract`, then `cd frontend && npm run api:types`, and
commit both: a test and a CI step fail otherwise. When the lexicon, the phrases or the parser change, run
`cd backend && python -m app.voice.phone_fixtures` and commit what it writes: the phone's parser (`src/voice/parse/`)
is checked word for word against those fixtures.
Passkeys use the browser's WebAuthn directly (`api/passkey.ts`, no library).
A browser binds with a code too (a VO's office bearers on a laptop): with no one signed in it shows Enrol, its key is
`native/browserDeviceKey.ts` (WebCrypto, not extractable, kept in IndexedDB beside its device id; no tokens kept, each visit signs in afresh);
then her own screens run as on her phone. On localhost, DEV_SIGN_IN still answers and the console runs.

## Tests (run both before calling a task done)

```bash
# Backend: needs PostgreSQL. Start the dev database once (127.0.0.1:5433), then run pytest.
docker compose --profile dev up -d dev-db
cd backend && python -m pytest -q

# Frontend
cd frontend && npm test && npm run build
```

The backend tests connect to `TEST_DATABASE_URL`
(default `postgresql+psycopg://lekhasakhi@localhost:5433/lekhasakhi_test`; the dev database needs no
password. A dev volume made before that change still asks for one: set `PGPASSWORD=lekhasakhi` in the shell.)

CI also runs a migration check (up, down, up, `alembic check`) and security scans: gitleaks,
Semgrep CE, Bandit, pip-audit and npm audit, plus a CycloneDX software bill of materials. A false
positive is silenced on its own line with `# nosemgrep: <rule>` and a comment saying why, never
by turning a rule off. Scan tools are pinned in `backend/requirements-scan.txt` and never shipped.
