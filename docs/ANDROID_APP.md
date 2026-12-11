# Lekha Sakhi Android app: the build guide

This is the function-level plan for the build-order stage "Offline Android app", plus the screens
that ride on it. It is written for the coding agents who will build the app, and for the person
handing them the work. It complements [PRODUCT_SPEC.md](PRODUCT_SPEC.md); where the two disagree,
the spec wins and this file gets fixed.

Checked against the code on 9 December 2026 (branch `books-and-approvals`, commit `441f4d7`). The
API reference in Appendix A was generated from the server's own OpenAPI spec that day.

## Contents

0. How to use this document
1. What the app is
2. The six rules, as app requirements
3. What exists today
4. Server work the app needs
5. App architecture
6. Native layer (`native/`)
7. Offline layer (`offline/`)
8. Stores: the one place screens get and change data
9. Voice on the phone (`voice/`)
10. Flow machines (`flow/`)
11. Screens and their workflows
12. End-to-end workflows
13. Errors, retries and what she hears
14. Security checklist for the app
15. Build plan: parts for agents
16. Open decisions
- Appendix A: every API endpoint today
- Appendix B: sync events (server built; app to build)
- Appendix C: proposal kinds and who signs

---

## 0. How to use this document

**One agent, one part.** Section 15 cuts the work into parts (S1 to S6 on the server, A1 to A8
in the app). Each part names what it needs, what it builds and when it is done. Give an agent
one part, plus sections 1 to 3 and the sections that part names.

**Before writing code, every agent reads:**

1. [CLAUDE.md](../CLAUDE.md): the six rules, conventions and module boundaries.
2. This document's sections 1 to 3, then its own part in section 15.
3. The code it will touch. This document says what to build; the code says what is there.

**Tags used below.**

- **[built]**: on the server today; call it as Appendix A says.
- **[server: to build]**: server work in section 4, needed first.
- **[app: to build]**: new app code.
- **[blocked]**: waits for a server module that does not exist yet (planner, livelihoods,
  notify, reports, federation, help, jobs).

**Words.**

| Word | Meaning |
| --- | --- |
| Group phone | The one phone that runs a meeting. It is the only writer of that meeting. It holds no passkeys. |
| Her phone | A member's or office bearer's own phone. Office bearers sign approvals here, with their fingerprint. |
| Console | The same app in a browser, for the bookkeeper and the CRP. |
| "haan" | Her spoken (or tapped) yes after a read-back. Nothing counts before it. |
| Proposal | A request that needs office bearers' signatures before it runs (`approvals`). All money going out is one. |
| Event | One signed, append-only record in the phone's local log, synced to the server (section 7). |
| Line | `{speak, show}`: `speak` is Devanagari for the voice, `show` is Roman Hindi for the screen. Most server responses carry one. |

---

## 1. What the app is

One React, Vite and TypeScript codebase, wrapped by Capacitor into one Android app, in three modes:

| Mode | Runs on | Who | What it does |
| --- | --- | --- | --- |
| Meeting mode | The group phone (device kind `group_phone`) | Bookkeeper or the office bearer running the meeting | Opens the meeting, takes attendance, runs each member's turn by voice, records group money, counts cash, closes and asks for the seal. Works with no internet. |
| Her space | Her own phone (device kind `personal`) | Every member; office bearers also sign here | Her khata (spoken only to her), her loan, approvals to sign with her fingerprint, consent and privacy, Ask Sakhi. |
| Console | A browser (no Capacitor) | Bookkeeper, CRP | Members and profiles, bylaws, bank accounts and reconciliation, passbook review, cut-off import, loans admin, books and reports, LokOS exports. |

The mode comes from the bound device's kind and the person's roles (section 5.3).

**Targets** (spec, "Targets to test"):

- Android 9 or later on entry-level phones.
- Read-back starts within 1.5 s of her finishing.
- A 20-member meeting's turns take under 30 minutes.
- One meeting syncs in under 10 s on a 2G-quality link.

**Stage acceptance** (spec, "Build order"): a meeting held in airplane mode syncs later with no
double entries.

---

## 2. The six rules, as app requirements

| Rule | The app must | The app must never |
| --- | --- | --- |
| 1. Voice first | Speak each screen's main point when it opens; make every number tappable to hear it; read back every amount in words before anything is saved; offer the keypad on every voice step | Save an amount before her "haan" |
| 2. The AI proposes, the women decide | Send what she said to the server's rules (online) or the local parser (offline); show the server's read-back | Let an LLM output become an amount, an attendance mark or a signature. LLM help (`/api/understand?extractor=llm`, Ask Sakhi) is online only, and only drafts. |
| 3. No single person moves money | Turn money going out into a proposal; collect signatures on each signer's own phone (online) or by QR (offline) | Hold a passkey on the group phone; let the requester sign her own proposal; post money that the server has not verified |
| 4. Offline first | Run a whole meeting from the local encrypted log and sync later, safely twice | Lose an event, or apply one twice |
| 5. LokOS-shaped | Use the server's names: meeting types `regular`/`cutoff`, modes `cash`/`bank`/`online`, institutions `VO`/`CLF`/`SRLM`/`Bank`/`Others` | Invent its own codes for these |
| 6. Private by default | Speak a member's balance on the group phone only during her own turn; block screenshots (`FLAG_SECURE`) on screens with balances; encrypt everything stored | Store an Aadhaar number; log a name together with an amount; show one member's balance to another |

**Conventions carried into TypeScript.**

- **Money:** whole rupees as `number`. Every amount passes `isWholeRupees(n)`, which means
  `Number.isSafeInteger(n) && n >= 0`. Never use a decimal or a float anywhere on the money path,
  including the event body.
- **Ids:** ULIDs, 26 characters, made on the phone. Pin one ULID library, or port
  `app.core.ids.new_id`. Ids made on the phone become the server's ids (section 4, S2).
- **Time:** ISO 8601 with offset, India time (`+05:30`). A meeting's date is fixed when it opens.
- **Hashes:** SHA-256 over canonical JSON. Canonical JSON means keys sorted, no spaces (`,` and `:`
  separators), UTF-8, non-ASCII left as is, and integers only. That is exactly
  `app.core.hashing.canonical_json`. One shared fixture file must give the same hex on both sides.
- **Speech:** every spoken line comes from a phrase file in Devanagari. Server lines arrive as
  `Line`. Lines made on the phone come from the cached `GET /api/phrases` plus the app's own
  `i18n/hi.json`, which is Devanagari too.

---

## 3. What exists today

### 3.1 Server [built]

FastAPI over PostgreSQL. It has 194 operations under `/api/v1` (Appendix A), one router per module,
and every route except health and sign-in sits behind `current_person`. Row-level security limits
each person to their groups.

| Module | What the app uses it for |
| --- | --- |
| `identity` | Device binding, device-key sign-in (15-minute access token, 30-day refresh token), passkeys, roles, consent, PINs, recovery of a lost phone |
| `registry` | Group profile, members, name variants, the offline member directory (`GET /api/directory`, versioned), bylaws, bank accounts, cut-off sheets |
| `meetings` | Start, opening quorum, attendance, agenda and dues, turns, group money, cash count, close, seal, practice meetings |
| `voice` | `POST /api/understand` (the Python parser and referee), `POST /api/stt`, `POST /api/tts`, dictation, `GET /api/phrases` |
| `ledger` | Positions, books, statements, corrections, "Hisaab jaanchiye" (`GET /api/books/check`) |
| `loans` | Requests, appraisal, the group's decision, disbursement as a proposal, schedules, overdue, group loans |
| `approvals` | Proposals, signature options, signatures, her consent, "kyun?", status lines, pause and resume |
| `bank` | Bank transactions, passbook and statement rows, reconcile, treasurer tasks, UPI requests |
| `integrations/lokos` | The cut-off, meeting and profile workbooks (`.xlsx`) |
| `sync` | A phone's signed events (`POST /api/sync/events`), what changed (`GET /api/sync/changes`), a new phone's snapshot (`GET /api/sync/snapshot`); section 4, S2 |

**Device sign-in, exactly as built.** It is how the app gets a token.

1. **Make a key.** The phone makes an ECDSA P-256 key. The public key is SPKI DER, base64url.
2. **Bind the phone.** Someone with `manage_people` calls `POST /api/devices` with
   `{person_id, public_key, app_version, kind: "personal"|"group_phone", label?, integrity_token?}`.
   The response is `DeviceOut` (`id`, ...). There is one group phone per group.
3. **Get a challenge.** `POST /api/sessions/challenge` with `{device_id}`. The response is
   `{challenge, expires_in}`.
4. **Sign it.** The signature is ECDSA-SHA256 over the bytes `"lekhasakhi:device:"` followed by
   `base64url_decode(challenge)`. Send it as DER, or as raw `r||s`, base64url.
5. **Sign in.** `POST /api/sessions` with `{device_id, challenge, signature}`. The response is
   `TokensOut`:
   `{access_token, access_expires_at, refresh_token, refresh_expires_at, person_id, device_id, token_type: "Bearer"}`.
6. **Refresh.** `POST /api/sessions/refresh` with `{refresh_token, challenge, signature}`, using a
   fresh challenge. Refresh tokens rotate.
7. **Sign out.** `POST /api/sessions/end`.

`backend/tests/identity/phones.py` is a working client of this contract. Copy it.

**Signing a proposal, exactly as built.**

1. **Ask for options.** `POST /api/proposals/{id}/signatures/options` with `{person_id}`. The
   response holds WebAuthn request options. Their challenge is single-use and bound to the
   proposal's `payload_hash`.
2. **Fingerprint.** The passkey's `get()` runs, with user verification required.
3. **Send it.** `POST /api/proposals/{id}/signatures` with `{credential, decision: "approve"|"reject", reason?}`.
   A reject needs a reason. The response is `ProposalOut`. The last yes that is needed runs the
   proposal, exactly once.

`backend/tests/authenticator.py` is a software passkey that shows the exact shapes.

**WebAuthn settings.**

- `WEBAUTHN_RP_ID` (default `localhost`).
- `WEBAUTHN_ORIGINS`, a comma-separated list of the site's addresses.
- `ANDROID_CERT_FINGERPRINTS` and `ANDROID_PACKAGE` add the Android app's origin, see S4.

### 3.2 Frontend today [built; restructured in A1]

These files live in `frontend/src`. A1 (10 December 2026) moved them into the section 5.1 folders.

| Path | What it is | Next |
| --- | --- | --- |
| `app/` | `App.tsx` starts the app: it signs in if it can, takes `me` (on a phone the kept copy at once, asked again in the background), and picks the mode with `mode.ts` (section 5.3). `GroupApp.tsx` holds today's screen switch, for the browser console (every screen) and the group phone (meeting screens only) | Built in A4: the enrolment and sign-in screens, and the phone's start (`store/device.ts`) |
| `api/client.ts` | The only `fetch`: `call(method, route, {path, query, body})` typed from `schema.d.ts`, under `/api/v1`. It sends the access token, refreshes it once on a 401, puts an `Idempotency-Key` on every write, and retries reads (section 13). `errors.ts` holds `ApiError` | Kept |
| `api/types.ts` | The app's names for the contract's types, each an alias of `schema.d.ts` (generated with `--default-non-nullable false`, so a field with a server default is optional) | Kept |
| `api/passkey.ts` | Browser WebAuthn (`navigator.credentials`), no library | Kept for the console; on Android the native plugin replaces it (A5) |
| `store/` | Section 8's online functions: `session.ts` (8.1, with the `DeviceKey` and `Keep` interfaces; on the phone `store/device.ts` gives them the Keystore key and the secure store), `meeting.ts` (8.2), `approvals.ts` (8.3), `me.ts` (8.4), `assistant.ts`, `console/group.ts` and `console/books.ts` (the parts of 8.5 today's screens use), and `types.ts`, the only place screens get types from | A2 adds the offline twin behind the same functions; A7 adds the rest of 8.5 with its screens |
| `flow/machine.ts` | The turn machine: a pure reducer `(state, event) -> state` whose `effect` field says what to do next. A turn opens on the server (`begin`, then `TURN_READY` speaks `dues.line`), and `record`/`confirm`/`correct` use `/turns/{id}/*` | Keep the pattern for every new machine |
| `flow/useMeetingFlow.ts`, `useNotesFlow.ts` | The hooks that run the effects. They get the store's functions as `calls`, so `flow/` imports no I/O | Kept |
| `flow/approvals.ts`, `cashCount.ts`, `notesMachine.ts` | Small machines with tests | Keep |
| `screens/meeting/`, `screens/console/` | Home, Quorum, Attendance, MemberGrid, Turn, Summary, Seal, NotesScreen; Members, Setup, Ledger, OfficeBearers, Settings | A7 regroups and adds the rest (section 11) |
| `screens/me/Home.tsx`, `screens/shared/Enrol.tsx`, `screens/shared/SignIn.tsx` | Her phone's first screen (savings and loan, each spoken to her on a tap; proposals she is asked to sign); a new phone's 8-digit code and whose phone it is; a bound phone that could not sign in, with a retry | A7 (her screens); Enrol and SignIn built in A4 |
| `voice/browserListener.ts` | The Web Speech API | Console and browser only |
| `voice/speaker.ts` | The browser's voices | Gains cached clips and Android TTS (A6) |
| `components/*` | AmountCard, Keypad, MicButton, MemberTile, NoteCounter, SignPanel, ProposalsPanel, SaveFile (a download that carries the token), ... | Keep; restyle later on design tokens |
| `architecture.test.ts` | Checks section 5.1's dependency direction on every test run, and that only `api/client.ts` calls `fetch`. `eslint.config.js` says the same in the editor | Kept |

**What today's app does not do.**

- **No sign-in screen in the browser.** It works only because `DEV_SIGN_IN` is on for localhost.
  On a phone the store signs in with the device key (A4).

(Offline mode came with A2, the phone-side parser with A3, and the Android app with A4.)

---

## 4. Server work the app needs

These are server parts. Build each one in `backend/app/<module>` under CLAUDE.md's rules: a new
Alembic migration for any table, an audit row on writes, a `fail(code, phrase_key)` on every
refusal, and tests.

### S1. A role check on every route, and `GET /api/me` [server: built]

Built on 10 December 2026. Before it, 118 routes checked only that someone was signed in and
that row-level security allowed the group. Now every `/api` route but health and sign-in passes
through one check, `backend/app/routes/access.py`, before it runs:

- `RULES` gives each route (`"METHOD /path"`) one rule:
  - an action from `identity.roles.PERMISSIONS`;
  - the record that names its group (`of`, for example the meeting in the path);
  - how to find the member it is about, when she may call it about herself (`own`).
- A route with no rule is refused. `tests/identity/test_access.py` fails when a route has no
  rule, or a rule has no route.
- The development user (localhost, `DEV_SIGN_IN`) may do anything but sign, as before.

| Action | Who holds it | Used for |
| --- | --- | --- |
| `run_meeting` | office bearers, bookkeeper | Every write in a meeting: turns, attendance, group money, loans, corrections, bank work, cash count, close, seal; the agenda and summary (each member's dues and payments); period close, share-out, settlement; pause and resume (each is still a proposal) |
| `see_books` | office bearers, bookkeeper, CRP | Every read of everyone's money: the books and statements, positions and balances, loans, proposals, bank rows and accounts |
| `manage_people` | office bearers, bookkeeper, CRP | Members and profiles, roles, phones, consent, PINs, voiceprints, Aadhaar checks, recovery, bylaws, bank accounts, the cut-off sheet, LokOS workbooks |
| `read_group` | every role, members included | Meetings and attendance, notes, group transactions, `GET /api/group/totals`, office bearers, roles, the directory, products, bylaws, `/proposals/mine`, signing (her passkey proves who she is), practice meetings, speech |
| signed in | anyone with a token | `/me`, config, phrases, languages, the consent notice, places; `POST /groups` (the route lets only a CRP or bookkeeper create) |
| admin | the development user only | `/demo/reset`, `/ledger/rebuild`, `/ledger/fingerprints/{day}` |

**Her own.** A member may also call these about herself, where her role holds `member_id`:

- her balance, position, dues, member profile and consents;
- her loans (`/loans?member_id=` and `/loans/{id}*`);
- her loan request's answer;
- her proposals (read, why, status, consent);
- the assistant's action for her;
- her UPI requests and their answers.

Appendix A's "Who" column lists every route's rule.

Two routes are new:

- **`GET /api/me`**: `{person_id, name, group_id, member_id, roles[], admin, device: {id, kind}}`.
  The app's mode switch depends on it.
- **`GET /api/group/totals`**: `{group_id, name, members, savings, loans_out, earnings, cash}`,
  with no names, for every member. `GET /api/group` (each member's balance) is `run_meeting`.

**Tested:** a member, a bookkeeper, a CRP and the president sign in with phones
(`tests/identity/phones.py`) and call every route. Each gets "not allowed" (403 `not_allowed`)
exactly where its role does not reach. A member reads her own balance, position, loans,
profile and consents, and gets 403 for another member's. She answers her own loan request and
not another member's.

**Still open (decision D6):** a member sees meeting lists, attendance and notes. If she should
see only totals, change those rules to `run_meeting`.

### S2. The `sync` module [server: built]. The heart of offline.

This is the spec's `sync` table, as `backend/app/sync/` (`service.py` holds the checks,
`events.py` each event type, `feed.py` the change feed; migration `0014`). The tests in
`backend/tests/sync/test_sync.py` are a working client of this contract: copy their `SyncPhone`.

| Function | Route | Job |
| --- | --- | --- |
| `accept_events` | `POST /api/sync/events` with `{device_id, events: Event[]}` (at most 50 events or 256 KB, else 413 `sync_batch_too_big`) | Check, store and apply a batch, in order. Returns `{results: [...]}`, one per event: `accepted` (`result`: the ids the service kept, and `lines` to say), `duplicate` (the first answer again, with `first_status`), or `refused` (`code`, `speak`, `show`). |
| `apply_event` | none (internal) | Call the same service function the online route calls (Appendix B), after the online route's own access rule (`routes/access.py`) |
| `changes_since` | `GET /api/sync/changes?cursor=<int>&limit=<1..500>` | What changed in her groups after the cursor: `{cursor, more, changes: [{seq, group_id, entity, entity_id, op, member_id, at}]}`. Ask again at once while `more` is true. |
| `device_snapshot` | `GET /api/sync/snapshot` | A new phone's starting state: group, directory, bylaws in force, the open meeting (with the phone that holds its lock), each active member's dues for it or for the next planned meeting, open proposals, `phrases_version`, and the `cursor` to read changes from. Only for a bound phone, and only `run_meeting` (it holds every member's dues). |
| `resolve_conflict` | none | Money events never merge: a refused one is stored, and shows in the change feed as `device_event` ("needs attention") for office bearers, the bookkeeper and the CRP. Profile edits are not events yet (see "Not built yet"). |

**The event envelope.** The phone builds this; the server checks every field.

```json
{
  "id": "01JF...",              // ULID made on the phone; the idempotency key
  "device_id": "01JE...",
  "seq": 42,                    // per device, from 1, no gaps
  "prev_hash": "ab12...",       // hash of this device's previous stored event; 64 zeros for seq 1
  "type": "turn.recorded",      // Appendix B
  "group_id": "01JD...",
  "meeting_id": "01JF...",      // or null (null is hashed too)
  "at": "2026-12-09T10:31:02+05:30",   // device time, with its offset; server receipt order decides
  "body": { },                  // integers only for money; no floats anywhere (confidence in thousandths)
  "hash": "9f3c...",            // sha256(canonical_json(every field above)), 64 lower-case hex
  "signature": "MEUCIQ..."      // ECDSA P-256 over b"lekhasakhi:event:" + bytes.fromhex(hash), base64url, DER or r||s
}
```

`canonical_json` is `backend/app/core/hashing.py`: keys sorted, UTF-8 without `\u` escapes, no
spaces, floats refused. The request must come from the same phone, signed in with its key: the
batch's `device_id` is the token's device (else 403 `sync_wrong_device`; the browser has none), and
a retired phone gets 401 `device_revoked`.

**What `accept_events` checks, in order.** The first refusal stops the batch: every later event
from the phone in it is refused with `sync_after_refused`, and can be sent again unchanged.

1. The phone is the batch's, bound, not retired, and of the event's group (`sync_wrong_device`,
   `device_revoked`, `sync_not_in_group`). A group phone writes only for its own group.
2. The signature verifies with the phone's public key (`sync_bad_signature`).
3. The hash recomputes from the canonical JSON, and `at` has an offset (`sync_bad_hash`,
   `sync_bad_body`).
4. `id` was not seen before. If it was, with the same hash, the answer is `duplicate` with the
   stored answer; with another hash, `sync_event_id_reused`. This comes before 5, because a resent
   event's `seq` is no longer the next one.
5. `seq` is the next one for the phone (`sync_seq_gap`), and `prev_hash` is the last stored
   event's hash (`sync_prev_hash`).
6. **The meeting lock.** The meeting the event writes in (from the turn, row or proposal it names,
   or the envelope) must be the envelope's `meeting_id` (`sync_meeting_mismatch`), and only the
   phone that started it may write in it (`meeting_locked`). `proposal.consented` is not locked:
   her "haan" may come from her own phone.
7. The online route's access rule (`not_allowed`), then the service function's own rules: the same
   refusals as online, for example `not_present`, `above_limit` or `books_sealed`.

An event refused at 1 to 5 is **not stored**: nothing in it can be trusted, and the phone's chain
stops there until someone looks. Unknown types (`sync_unknown_type`), bad bodies (`sync_bad_body`)
and refusals at 6 and 7 **are stored** as refused: the event keeps its place in the phone's chain,
the next event chains on it, and office bearers see it under "needs attention". Each event runs in
its own savepoint, so a refusal undoes only that event; the whole batch commits once at the end.

**Three server changes that sync needs (built).**

- **Ids from the phone.** `open_meeting`, `start_turn`, `add_group_transaction`,
  `record_bank_transaction`, `request_loan`, `add_utterance` and `create_proposal` (with
  `propose_withdrawal` and `propose_disbursement`) take an optional `id`. A proposal an event makes
  takes the event's own id. An id already used is refused (`id_taken`). A cash count has no row of
  its own, so it has no id.
- **A change feed.** The `change` table: `seq`, `group_id`, `entity`, `entity_id`, `op`
  (`insert`/`update`), `member_id`, `at`. A row is written in the same transaction as each write of
  a group, member, bylaws, meeting, attendance, turn, turn row (`transaction`), group transaction,
  bank transaction, loan request, loan, proposal, journal entry and refused event. Its `seq` is
  given at commit, under a short lock, so `seq` follows commit order and a cursor never skips a row
  that committed late. A member reads the group, members, bylaws and meetings, and rows about her
  own self; office bearers, the bookkeeper and the CRP (`see_books`) read everything.
- **Storage.** The `device_event` table, append-only (a database trigger refuses changes): the
  envelope, `received_at`, `status`, the code, and the answer (`result`, without the lines said
  back).

**Done when (met):**

- A script posts a whole meeting's events, then posts them again. The books are the same, and
  every second answer is `duplicate` (`test_a_whole_meeting_posted_twice_leaves_the_books_the_same`).
- A gap in `seq`, a bad signature, a revoked device and a second writer to a locked meeting are
  each refused, with a code.
- `changes_since` returns only her groups' rows.
- The build plan's check: the same meeting held online and sent as events gives the same totals
  for the seal (`test_a_meeting_from_events_equals_the_same_meeting_held_online`).

**Not built yet.**

- **The lock binds sync only.** An online write from another phone into a locked meeting is not
  refused yet.
- **Profile edits** are online only; `profile_changed` comes with them.
- **Her own phone's snapshot**: `GET /api/sync/snapshot` needs `run_meeting`. Her phone reads
  `GET /api/me` and her own position instead.

### S3. Signatures made offline, carried by QR [server: built]

Online, a signing challenge comes from the server (`begin_signature`) and is used once. Offline
there is no server, so the phones make the challenge and the server checks it at sync. Decisions
D2 (a) and D4 (72 hours) are taken. The tests in `backend/tests/sync/test_offline_signatures.py`
are a working client: copy their `sign` helper.

- **What is signed.** The office bearer signs the hash of the request event: the event whose
  apply created the proposal. For example `meeting.started` for the opening quorum,
  `group_transaction.answered` for an expense, `withdrawal.requested`, `turn.corrected`,
  `bank_transaction.answered`, `loan.disbursement_requested` or `meeting.seal_requested`. Both
  phones can compute that hash offline. Each event's hash also covers the one before it
  (`prev_hash`), so it vouches for everything the group phone recorded up to then, the amounts
  included. Every accepted event that made a proposal answers with its `proposal_id`.
- **The challenge.** The WebAuthn challenge is the 32 bytes
  `sha256("lekhasakhi:offline-sign:" + subject_hash + ":" + nonce + ":" + issued_at)` (UTF-8),
  sent to the passkey as base64url. `subject_hash` is the event's 64 hex characters, `nonce` is
  16 random bytes from the group phone as base64url (22 characters), and `issued_at` is the group
  phone's ISO time with its offset, exactly as it appears in the QR. On the server this is
  `identity.passkeys.offline_challenge`.
- **The QR flow.** The group phone's QR holds `{subject_event_id, subject_hash, nonce, issued_at}`
  and the spoken read-back. Her phone reads it aloud, she touches her fingerprint (user
  verification required), and her phone shows a QR with `{person_id, decision, reason, credential}`.
  The group phone appends a `signature.offline` event with
  `{subject_event_id, person_id, decision, reason, nonce, issued_at, credential}`, after the
  subject event in its own log.
- **Verify on sync** (`approvals.add_offline_signature`). Once the subject event is applied and
  its proposal exists, the server runs every online check (the proposal is waiting and unchanged;
  she holds an office-bearer role it needs; she is not the requester or the member it is for; she
  has not signed it; she is present at the meeting, or signing the opening marks her present; her
  live passkey, user verification, rp id and origin; a reject needs a reason), and in place of
  the stored challenge:
  - the challenge, recomputed from the subject event's stored hash, the nonce and `issued_at`;
  - the nonce has not been used in the group before (the `offline_nonce` table);
  - `issued_at` is no more than 72 hours before the server receives it, and no more than 15
    minutes after (a phone's clock may run fast);
  - the subject event is an accepted event of the same group that made this proposal.
  Then the signature is stored with `subject_event_id`, `subject_hash`, `nonce` and `issued_at`.
  The last yes that is needed runs the proposal, exactly once, as online.
- **Checked again.** "Hisaab jaanchiye" (`GET /api/books/check`) re-verifies an offline signature
  from what it stored, and checks that its subject event made that proposal.
- **Until then.** The phone shows the money as "approved, waiting for check". Nothing posts
  until the server has verified it.

Refusal codes: `offline_sign_too_old`, `offline_sign_future`, `offline_nonce_used`,
`offline_sign_bad` (a bad nonce or time), `subject_unknown` (the subject event is not applied, or
made no proposal), `passkey_not_hers` (the wrong person's key), `passkey_failed` (the challenge or
the assertion does not check out), and the online ones (`not_waiting`, `own_request`,
`signed_already`, `not_present`, `reason_needed`).

**Done when (met):**

- An assertion over an offline challenge verifies once: the same answer sent again is refused.
- The same nonce is refused the second time.
- An assertion that is too old, signed by the wrong person or over the wrong subject is refused.
- A meeting opened, spent from and sealed with offline signatures only passes "Hisaab jaanchiye".

**Mind the counter.** A passkey that keeps a signature counter must see its signatures checked in
the order it made them; Android's passkeys report no counter, so this matters only for a security
key. The group phone appends signatures in the order it scanned them.

### S4. Passkeys and the first phone on Android [server: built]

Decisions D1 (a), for phones, and D3 (a) are taken. The site is `lekhasakhi.onera.in`. The tests
in `backend/tests/identity/test_enrolment.py` are a working client.

**The relying party.** Production sets:

- `WEBAUTHN_RP_ID=lekhasakhi.onera.in`
- `WEBAUTHN_ORIGINS=https://lekhasakhi.onera.in`
- `DEV_SIGN_IN` off. The server refuses to start with it on for a real domain.

**The Android origin (D3).**

- The app calls Credential Manager natively. Credential Manager reports the origin
  `android:apk-key-hash:<base64url of the signing certificate's SHA-256>`.
- `ANDROID_CERT_FINGERPRINTS` lists the app's signing certificates, comma-separated, in the form
  `./gradlew signingReport` prints them (`AB:CD:...`): the release key and the debug key.
- Each fingerprint adds one origin. Registering a passkey and signing both accept these origins
  (`Settings.passkey_origins`).
- A malformed fingerprint stops the server from starting, because a passkey would otherwise
  fail without a reason.
- `ANDROID_PACKAGE` is the app's package name (default `in.onera.lekhasakhi`).

**Digital Asset Links.**

- `GET /.well-known/assetlinks.json` needs no token. FastAPI serves it.
- It names the package and the fingerprints, with the relations `handle_all_urls` and
  `get_login_creds`. It is `[]` when no fingerprint is set.
- Android fetches it from `https://lekhasakhi.onera.in/.well-known/assetlinks.json`. The site
  must answer there over HTTPS, without a redirect.

**Enrolment codes (D1).** Binding a phone needs a signed-in people manager, so the first phone
cannot bind itself. A code solves that.

| Step | Route | Who | What happens |
| --- | --- | --- | --- |
| Make | `POST /api/enrolments` `{person_id, kind}` | `manage_people` (a CRP, the bookkeeper, an office bearer) | Returns `{id, code, person_id, kind, expires_at}`. The code has 8 digits and is shown only this once: she hears it or reads it. It works once, for 15 minutes, for one person and one kind of phone. A `group_phone` code binds the maker's group's phone. The person must already have a role in the group. |
| Redeem | `POST /api/enrolments/redeem` `{code, public_key, app_version, kind, integrity_token?}` | no token | The phone is bound as if the code's maker had bound it, with Play Integrity when it is configured. Returns `DeviceOut`. The phone then signs in as section 3.1 shows. |

- **Stored.** Only a hash of the code is kept.
- **Wrong codes.** A wrong code matches no row, so each wrong try counts against every open
  code. After 5 wrong tries an open code is dead, and its maker makes a new one. A guesser gets at
  most 5 tries at each code, out of 100,000,000.
- **Refusals.**
  - `enrolment_code_wrong` (401)
  - `enrolment_used` (409)
  - `enrolment_expired` (410)
  - `enrolment_locked` (403, after 5 wrong tries)
  - `enrolment_kind_mismatch` (422)
  - `bind_device`'s own refusals (`device_known`, `group_phone_exists`,
    `device_integrity_failed`)

  Only a wrong code changes anything. Every other refusal leaves the code open.
- **Audit.** Three rows: `enrolment_made`, `enrolment_refused` (with its code) and
  `device_bound` (`by: enrolment`). Each request also leaves its `api_write` row.

**The first person on a new server.** The server's operator runs:

```bash
docker compose exec app python -m app.identity.enrolment --name "Asha Devi" --group-name "Jai Maa Durga SHG"
```

- The command makes the person and the SHG, in draft, with her as its CRP.
- It prints her code. Her phone redeems it and signs in.
- She then fills in the SHG's profile, adds its people and makes their codes.
- `--person <id>` makes a new code for someone who already exists.

**Not built yet.**

- **Console sign-in by passkey** (D1's second half, `POST /api/sessions/passkey`) waits for the
  console part. Today a session belongs to a bound phone, so the laptop needs a session without a
  device key, or a browser device key in WebCrypto. The console part decides which.
- **The HTTPS site itself** (Caddy or a host in India, and the DNS record at GoDaddy) is set up
  when the server is first hosted.

### S5. One API contract [server: built]

Built on 10 December 2026.

- **Versioned.** Every route is under `/api/v1`, and only `/api/v1` is in the OpenAPI document.
  `/api` serves the same routes, unlisted; the web app moved to `/api/v1` in A1, and the server's
  own tests still call `/api`. Both go
  through the same role check (S1).
- **Named.** Every operation's `operationId` is `<module>_<function>`, for example
  `meetings_withdrawal` or `loans_loan_detail`, and none repeats.
- **Typed.** Every route has a response model; 62 routes that returned a plain `dict` now
  return a declared model. Most come from the module's own classes (`app/core/shapes.py`,
  `app/{ledger,loans,bank}/schemas.py`), so a field added to a table shows in the types.
  Recording every response in the full test suite before and after showed no field lost. Only
  these are not JSON models:
  - WebAuthn's own options (`people_passkey_options`, `proposals_signature_options`), passed to
    the platform as they are;
  - downloads (CSV, Markdown or JSON notes, LokOS `.xlsx`), each with its content type;
  - sign-out (204).
- **Drift fails.** `frontend/src/api/openapi.json` is the committed document:
  - `cd backend && python -m app.contract` writes it;
  - `cd frontend && npm run api:types` writes `src/api/schema.d.ts` from it (openapi-typescript
    7.13.0, pinned, dev only).
  - `tests/test_contract.py` fails when the document and the server differ. A CI step fails
    when `schema.d.ts` and the document differ. Both were made to fail once on purpose.
- **Savings withdrawals.** `POST /api/v1/meetings/{id}/withdrawals`
  `{member_id, amount, savings_type}`:
  - `savings_type` is one of compulsory (default), voluntary, health_savings,
    food_security_savings.
  - It is checked against that type's balance and the cash the group holds.
  - It makes a `withdrawal` proposal, read back with the savings type. It stays a draft until
    her own "haan" (`POST /proposals/{id}/consent`); then two office bearers sign.
  - The executor checks again and debits that type's account.
  - Ask Sakhi's withdrawals (no type) still take from compulsory savings.
- **Legacy turn routes.** `/api/v1/transactions*` are marked deprecated. The app uses
  `/meetings/{id}/turns` and `/turns/*`.
- **Safe retries.** Any write may send `Idempotency-Key` (8 to 100 of `A-Z a-z 0-9 _ . : -`;
  the app uses the event id). The answer is kept for 24 hours per person and key
  (`app/core/idempotency.py`, table `idempotent_request`, migration 0013, system scope only):
  - A repeat gets the first answer with `Idempotent-Replayed: true`, and the route does not
    run again.
  - The same key with another body or path: 422 `idempotency_key_reused`.
  - A repeat while the first still runs: 409 `idempotency_in_progress`.
  - A 5xx is not kept, so the retry runs.

### S6. Waiting for later server modules [blocked]

| App need | Server module | Until it exists |
| --- | --- | --- |
| Push when a proposal needs her | `notify` | Poll `GET /api/proposals/mine` every 20 s while her phone's app is open; on Android, a periodic WorkManager check every 15 min |
| Member photos | object storage (registry `photo_key`) | Tiles show initials and a colour |
| Receipts by WhatsApp voice note | `notify`, `reports` | Speak the receipt on the spot; share text |
| Goals, schemes, income diary | `planner`, `livelihoods` | Hide those tiles |
| Federation console | `federation` | Not in the app |

---

## 5. App architecture

### 5.1 Folders (the spec's layout)

```
frontend/
  android/            Capacitor Android project and our plugins (A4, built)
  capacitor.config.ts
  src/
    app/              Shell, mode switch, router, providers (A1)
    api/              schema.d.ts (generated), client.ts (token-aware fetch), errors.ts (A1)
    store/            The only place screens get and change data: online and offline behind one interface (section 8)
    offline/          Event log, outbox, pull, local balances, meeting lock, offline signatures (A2)
    testing/          Test-only helpers, such as a software passkey; no app code imports it (A2)
    native/           Device key, passkeys, secure store, database, QR, screen security (A4, A5)
    voice/            Today's listener and speaker, plus parse/ (the local parser), readback/, sherpa/ (A3, A6)
    flow/             Today's machines, plus quorum, attendance, request, groupMoney, cashCount, close, seal, approval (A7)
    screens/
      meeting/        Group phone
      me/             Her own phone
      console/        Bookkeeper and CRP, in a browser
      shared/         Sign-in, enrolment, consent, language, help, settings
    components/       Today's, plus new ones
    i18n/             hi.json (app-only lines, Devanagari), number words, formats
    design/           Tokens, icons, motion, sounds
```

**Dependency direction, enforced by an ESLint import rule.**

- `screens` import only `store`, `flow`, `components`, `voice`, `i18n` and `design`.
- `store` imports `api`, `offline` and `native`.
- `flow` imports nothing that does I/O.

### 5.2 Runtime pieces

All versions are pinned exactly in `package-lock.json` and Gradle, under CLAUDE.md's rule that
nothing new comes in without a reason.

| Need | Choice | Notes |
| --- | --- | --- |
| Shell | Capacitor 9.1.1 (built in A4) | `androidScheme: "https"`. The web build is bundled, not loaded from the server; the server's address is built in from `VITE_SERVER_URL`, and the server allows the page's origin `https://localhost` (`APP_ORIGINS`, CORS, no cookies). Plugin logging is off (`loggingBehavior: 'none'`): it would put names and amounts in the phone's log. `@capacitor/cli` pulls an old `tar`; an npm override pins `tar` 8.1.7, so `npm audit` is clean |
| Encrypted database | SQLCipher for Android (`net.zetetic:sqlcipher-android` 4.21.0) behind our own small plugin, `LocalDb` (built in A4) | Chosen over `@capacitor-community/sqlite`: fewer dependencies, and the key never reaches the web code. Key: 32 random bytes made in Java on first run, kept in the secure store as `db_key`, used as a raw key |
| Device key | Our own small plugin, `DeviceKey` (Java, built in A4) | P-256 in the Android Keystore; StrongBox when present; not exportable |
| Passkeys | Our own small Kotlin plugin, `Passkeys`, over `androidx.credentials` (Credential Manager) | Decision D3. It returns the same JSON shapes as the browser's WebAuthn, so the server code does not change. |
| Secure store | Our own plugin, `SecureStore` (Java, built in A4) | Each value is encrypted with an AES-256-GCM key in the Keystore and kept in app-private preferences, its name bound in as associated data. The web code may use one name, `session` (device id, tokens and the kept `me`) |
| QR | Render: a pinned JS QR encoder. Scan: a pinned ML Kit barcode plugin | Offline approvals and enrolment |
| On-device speech | sherpa-onnx (Kotlin AAR), our own plugin `Sherpa` | VAD, then ASR; models downloaded per language (A6) |
| Speaking | Cached clips of fixed lines, then Android `TextToSpeech` for names and amounts, then server `POST /api/tts` when online | |
| Background | WorkManager (outbox flush, proposal poll) | A small Kotlin plugin, or Capacitor background tasks |

### 5.3 Mode switch (`app/`)

```
start
  ├─ no device key in SecureStore ──▶ shared/Enrol (S4 enrolment code) ──▶ bound
  ├─ no valid tokens ──▶ sign in with the device key (section 3.1) ──▶ tokens
  ├─ GET /api/me (S1), cached for offline
  │    device.kind == "group_phone" ─▶ meeting/Home
  │    device.kind == "personal"    ─▶ me/Khata   (office bearers also see me/Approvals)
  └─ running in a browser (no Capacitor) ─▶ console/ (passkey sign-in, D1, built with the console; today DEV_SIGN_IN on localhost)
```

Offline, the app uses the cached `me` and the last snapshot. It never asks for sign-in while
offline: tokens are needed only to sync.

### 5.4 Online and offline: one path

- **Meeting writes always go through the event log.** On the group phone, every meeting write
  (attendance, turns, group money, requests, cash count, close, seal request) is appended to the
  local log first. Online, the outbox flushes it at once. Offline, it waits. There is one code
  path, and it is tested the same way both times.
- **Until the offline core exists, write online.** Before A2, part A1 uses the online calls of
  section 8 directly. The store interface stays the same, so A2 swaps the implementation without
  touching screens.
- **Everything else is online.** Reads, her phone and the console call the API, and cache what
  they show for offline viewing ("as of last sync").

---

## 6. Native layer (`native/`) [app: device key, secure store and database built in A4; QR and passkeys in A5; screen security and integrity in A8]

`native/deviceKey.ts` holds the `DeviceKey` interface below, which signs only the two prefixes,
and `native/webDeviceKey.ts` a WebCrypto version for the browser and tests.

**Built in A4 (11 December 2026).** The plugins are Java, in
`frontend/android/app/src/main/java/in/onera/lekhasakhi/plugins/`, registered in `MainActivity`:

- `DeviceKey` (`Keys.java`, `DeviceKeyPlugin.java`): `ensure`, `sign` (the prefix is checked in
  Java too), `forget`. TS: `native/androidDeviceKey.ts`.
- `SecureStore` (`SecureVault.java`, `SecureStorePlugin.java`): `get`, `set`, `remove`, for the
  name `session` only. TS: `native/secureStore.ts`.
- `LocalDb` (`LocalDb.java`, `LocalDbPlugin.java`): `run` (statements in one transaction), `all`
  (rows), `destroy`. TS: `native/db.ts` (`phoneDatabase`), which `offline/sqlStorage.ts` uses.
- `NativeTest.java` runs on a connected phone (`./gradlew connectedDebugAndroidTest`): the key
  signs only its prefixes and verifies; a stored value is ciphertext and bound to its name; the
  database file does not start with "SQLite format 3" and a wrong key cannot open it.
- `store/device.ts` wires them at start: `useThisPhone` (session on the Keystore key and the
  secure store), `startGroupPhone` (the event log in the database, synced every 30 seconds while
  the app is open), `keptPhrases`.

**Built in A5 (11 December 2026).**

- `QrScanner` (`QrScannerPlugin.java`, `QrScanActivity.java`, `QrFrames.java`): `scan({prompt})`
  asks for the camera once, then reads QR codes with CameraX and ML Kit's bundled barcode model
  (no network) until it has every frame of one payload, and returns them; closed, it says
  `cancelled`. TS: `native/qr.ts` (`scanFrames`, and `qrMatrix`, which draws with
  `qrcode-generator`).
- `Passkeys` (`PasskeysPlugin.java`): `create` and `get` hand WebAuthn's JSON to Credential
  Manager and give its JSON back; a closed prompt says `cancelled`. TS: `native/passkeys.ts`.
  `store/approvals.ts` uses it on Android (registering her passkey and signing online) and
  `store/offlineApproval.ts` for signing by QR.
- Frames (`offline/qrFrames.ts`): `LS1:<n>/<total>:<crc32>:<data>`, the payload's canonical JSON,
  deflated and base64url, 600 characters to a frame; the reader takes them in any order and
  checks the CRC.
- The ask and the answer (`offline/offlineSign.ts`): `askQr`/`readAsk` carry the S3 subject, the
  nonce, its time and the line to read; `answerQr`/`readAnswer` carry her person id, decision,
  reason and passkey assertion, and must match the ask.
- `flow/offlineApproval.ts`: the group phone's `asker` (show, scan her answer, check, done at
  three) and her phone's `signer` (scan, hear, haan or nahi with a reason, fingerprint, show
  her answer). Screens: `components/QrApprovalPanel.tsx` on the meeting's opening and its seal,
  and `screens/me/ScanToApprove.tsx` ("QR se manzoori" on her home).
- `QrScanTest.java`: on the phone, ML Kit reads a full 600-character frame drawn by zxing, and
  the frame collector keeps it.

Each function is a TypeScript wrapper over a Capacitor plugin. In the browser it falls back to
Web APIs, or reports `unavailable`.

| Function | Signature | Job | Rules |
| --- | --- | --- | --- |
| `deviceKey.ensure` | `(): Promise<{ publicKey: string }>` | Create the P-256 key once (alias `lekhasakhi-device`) and return the SPKI DER public key, base64url | Not exportable. No fingerprint needed to use it: sign-in must be silent, since the phone itself is the factor. |
| `deviceKey.sign` | `(prefix: string, data: Uint8Array): Promise<string>` | ECDSA-SHA256 over `prefix + data`, DER, base64url | Prefixes: `lekhasakhi:device:` for sign-in, `lekhasakhi:event:` for events. Refuse any other prefix. |
| `secureStore.get/set/remove` | `(key: string, value?: string)` | Keep the refresh token, the database key and `me` | Never put tokens in `localStorage` or in the SQLite file |
| `openDatabase` | `(): Promise<Db>` | Open the SQLCipher database `lekhasakhi.db`, running migrations from `offline/schema.ts` | The key comes from `secureStore`, made on first run |
| `registerPasskey` | `(personId: Id): Promise<void>` | Calls options (`POST /api/people/{id}/passkeys/options`), then Credential Manager `createCredential`, then `POST /api/people/{id}/passkeys` with `{credential, device_label}` | Only on her own phone (`device.kind == "personal"` and `me.person_id == personId`). Refuse on the group phone. |
| `signWithFingerprint` | `(proposalId: Id, decision: "approve"\|"reject", reason?: string): Promise<Proposal>` | Calls options (`POST /api/proposals/{id}/signatures/options` with `{person_id: me.person_id}`), then `getCredential` with user verification, then `POST /api/proposals/{id}/signatures` | First read back what she is signing (`proposal.read_back`) and hear her "haan". A reject asks for her reason by voice. |
| `signOffline` | `(subject: OfflineSubject): Promise<OfflineSignature>` | Builds the S3 challenge from `{subject_hash, nonce, issued_at}`, runs `getCredential` and returns the assertion | Reads the subject's summary aloud from the QR before her fingerprint |
| `qr.show` | `(payload: object): void` | Draws one QR of `canonical_json(payload)`, compressed and base64url | At most about 1,500 bytes. Larger payloads split into numbered frames. |
| `qr.scan` | `(): Promise<object>` | Scans one or more frames and checks a CRC and the version | |
| `screenSecurity.set` | `(on: boolean): void` | Sets `FLAG_SECURE` on screens that show balances | Turn it on for khata, turn, summary and console books |
| `integrity.token` | `(): Promise<string \| null>` | Play Integrity token for `POST /api/devices` | The server's checker is pluggable and says "not set" today |

### 6.1 Building and running the app (A4)

Gradle runs on Android Studio's own Java. Keep memory low: `gradle.properties` caps Gradle at
1.5 GB and two workers, with no daemon left running.

```bash
cd frontend
npm run android:sync          # web build with VITE_SERVER_URL (default https://lekhasakhi.onera.in), then cap sync
cd android
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
./gradlew assembleDebug                   # app/build/outputs/apk/debug/app-debug.apk
./gradlew connectedDebugAndroidTest       # NativeTest on the phone plugged in by USB
```

**Against a server on the laptop.** The debug build alone may use plain http, and only to
`localhost` (`network_security_config_debug.xml`); the release build is https only.

```bash
VITE_SERVER_URL=http://localhost:8000 npm run android:sync     # then assembleDebug as above
adb reverse tcp:8000 tcp:8000                                   # the phone's localhost:8000 is the laptop's
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
```

The first person's code comes from `python -m app.identity.enrolment` (section 4, S4), and a
group phone's from `POST /api/enrolments` with `kind: "group_phone"`.

**Dependencies are locked and checked.** Every library resolves to the version in
`app/gradle.lockfile` (and the build's plugins to `buildscript-gradle.lockfile`), and Gradle checks
each file's SHA-256 against `gradle/verification-metadata.xml`. After adding or changing a library:

```bash
./gradlew dependencies app:dependencies buildEnvironment --write-locks
./gradlew --write-verification-metadata sha256 assembleDebug assembleDebugAndroidTest assembleRelease
```

and commit the three files.

If the Gradle wrapper cannot download Gradle (its Java timed out on this Mac while `curl`
worked), download the zip named in `gradle/wrapper/gradle-wrapper.properties` with `curl` into
`~/.gradle/wrapper/dists/gradle-<version>-all/<hash>/`; the wrapper checks the pinned SHA-256.

### 6.2 What A4 leaves for later

- **Voice.** The code is typed: saying it waits for on-device listening (A6, D8). Lines are
  spoken by Android's TextToSpeech since A6 (the WebView itself has no Hindi voice).
- **Passkeys** in the app: built in A5 (section 6.3 says what waits).
- **A revoked phone** is not wiped yet: `DeviceKey.forget`, `LocalDb.destroy` and
  `secureStore.remove` exist, and A8 calls them on a `device_revoked` answer.
- **Release build.** No release signing key, certificate pins, launcher icon or CI Android build
  yet (A8). The icons are Capacitor's.
- **Offline figures.** The group's khata shows 0 offline (the snapshot does not carry it), and a
  meeting started offline on a day that is not in the calendar uses the snapshot's dues, which
  are for the next planned meeting.
- **D7.** Android 9 (API 28) is the minimum; passkeys on it are checked in A5.

### 6.3 What A5 leaves for later

- **Passkeys are not yet tried on a phone.** They need the hosted site: Credential Manager checks
  `https://<rp id>/.well-known/assetlinks.json`, and the server accepts the app's origin only once
  `ANDROID_CERT_FINGERPRINTS` names its certificate (`./gradlew signingReport` gives the debug
  one). Until then, signing by QR is checked in Vitest with a software passkey, and against a
  real server by `scripts/live-sync.sh`; the camera reading frames is checked on the phone.
- **Her phone trusts the line in the ask.** She hears what the group phone wrote; her signature
  is over the request event's hash, so the server refuses it if the event differs, but a group
  phone that lied in the line alone is caught only by the others reading the same QR.
- **The group phone check is in the store, not the plugin.** The group phone refuses to sign by
  QR in `store/offlineApproval.ts`; the native plugin itself does not know which phone it is on
  (A8).
- **"Manzoor, jaanch baaki".** After three yeses the meeting opens on the phone; the server checks
  each signature at sync, and a refused one shows in the outbox like any refused event.
- **The seal** asked by QR is made by the server when the phone syncs; until then the screen says
  the three said yes and the seal waits.

---

## 7. Offline layer (`offline/`) [app: built in A2; the phone's database in A4]

Built on 11 December 2026, in `frontend/src/offline/`: `canonical.ts` (canonical JSON, sha256,
base64url, checked against the server by the shared `canonical.fixtures.json`), `ids.ts`, `log.ts`
(`appendEvent`, `meetingLock`), `outbox.ts` (`flushOutbox`), `pull.ts` (`pullChanges`,
`loadSnapshot`, `loadDirectory`), `local.ts` (`expectedCash`, `cashAwaitingApproval`,
`localPosition`) and `offlineSign.ts` (the S3 challenge, the QR ask, `addOfflineSignature`).
`live.test.ts` runs a whole meeting made offline, its office bearers signing by QR, against a real
server (`frontend/scripts/live-sync.sh`; the CI job `offline-sync`). What is not there yet:

- **The phone's database (A4).** `storage.ts` is the interface, with an in-memory version for
  the browser and tests. `sqlStorage.ts` keeps it in the tables of `schema.ts` (numbered
  migrations), on SQLCipher on the phone and on Node's own SQLite in Vitest (`testing/nodeDb.ts`);
  `storage.test.ts` runs the same checks on both, and `groupPhone.test.ts` runs its meetings on
  both. Triggers keep the log's rules in the database itself: an event's signed fields never
  change, it is never deleted, and it is answered once. The caches are named JSON entries in one
  `cache` table (`snapshot`, `directory`, `phrases`, `position:<member id>`), not a table each.
- **Caches from the change feed.** The feed names what changed, not its contents, so `pullChanges`
  reads the snapshot again when anything changed, the directory when a member or the group
  changed, and the phrases when their version moved. Open proposals come with the snapshot.
- **Positions.** The snapshot now carries each active member's `positions` (savings and loan),
  so the group phone applies the kisht rules offline and `localPosition` starts from them. Her own
  phone's `position:<member id>` entry is filled when `myPosition` is wired (A7).
- **The store on the group phone (built after A3).** `store/groupPhone.ts`: once `store/device.ts` calls
  `useGroupPhone(phone)`, every meeting write of section 8.2 is `appendEvent` then a flush. When the
  server answers, a refusal is thrown with its spoken reason; offline, the phone answers from the
  log and the snapshot in the online route's shape (dues line, read-back, "saved", cash count,
  summary). The turn is understood on the phone (`understandLocal`). Reads ask the server first,
  and go straight to the phone's answer while the outbox is backing off. `live.test.ts` runs a
  meeting through the store with the network cut and checks the server's summary after sync.
  Offline it cannot give the kisht's interest and principal split or the shortfall line (the
  schedules are the server's), the group's khata, or the list of past meetings. `isYes` in
  `local.ts` (the cash rule) is still a short word list; the turn uses the real `yesNo`.
- **Money going out.** The phone cannot know offline when a proposal's rules are met (the rules
  table is the server's), so `expectedCash` leaves proposals out and `cashAwaitingApproval` says
  how the cash box changes once they are carried out. The cash count screen shows both.

### 7.1 Tables in the phone's database

| Table | Columns | Notes |
| --- | --- | --- |
| `event` | `id`, `seq`, `prev_hash`, `type`, `group_id`, `meeting_id`, `at`, `body` (JSON), `hash`, `signature`, `status` (`waiting`\|`sent`\|`accepted`\|`duplicate`\|`refused`), `result` (JSON), `error_code`, `sent_at`, `answered_at` | Append-only: never update `body`, never delete. `status` and `result` change once. |
| `outbox_state` | `device_id`, `last_seq`, `last_hash`, `next_try_at`, `backoff_ms` | One row |
| `sync_state` | `cursor`, `last_sync_at`, `directory_version`, `phrases_version`, `snapshot_at` | |
| `directory` | One row per `DirectoryEntryOut` | From `GET /api/directory` |
| `meeting_cache` | Meeting, attendance, turns and the dues of the open or next meeting | From the snapshot and changes |
| `position_cache` | Her own position (her phone); each member's position (group phone, shown only in her turn) | From the snapshot and changes |
| `proposal_cache` | Open proposals with `status_line` | From `GET /api/proposals/mine` (her phone) or changes |
| `attention` | Refused events to show office bearers | From results and changes |
| `phrase_cache` | `GET /api/phrases` | For offline lines |

### 7.2 Functions

| Function | Signature | Job | Rules |
| --- | --- | --- | --- |
| `appendEvent` | `(type: EventType, body: object, opts: { meetingId?: Id }): Promise<Event>` | Builds the envelope (section 4, S2), hashes and signs it, and writes it in one database transaction | `seq = last_seq + 1`, `prev_hash = last_hash`. Body money must pass `isWholeRupees`. Refuse while `meetingLock` belongs to another device. |
| `flushOutbox` | `(): Promise<FlushResult>` | Sends `waiting` events in `seq` order, in batches (at most 50 events or 256 KB), to `POST /api/sync/events`, and stores each result | Backoff 1 s, 2 s, 4 s ... capped at 5 min, with jitter. A network error leaves events `waiting`, so sending twice is safe. A `refused` event goes to `attention`; the batch's later events are sent again next time. |
| `pullChanges` | `(): Promise<void>` | `GET /api/sync/changes?cursor=` until empty, applied to the caches | If `directory_version` changed, re-download `GET /api/directory` |
| `loadSnapshot` | `(): Promise<void>` | First run, or after a long gap: `GET /api/sync/snapshot` | Only on a bound device |
| `localPosition` | `(memberId: Id): Position & { asOf: string, provisional: boolean }` | Server position at the last sync, plus this device's accepted-but-not-yet-pulled and waiting events | Show "pichhle sync tak" ("as of last sync") whenever `provisional` |
| `meetingLock` | `(meetingId: Id): "mine" \| "other" \| "none"` | Is this phone the meeting's writer? | Set by the `meeting.started` event of this device. Other phones get the meeting read-only. |
| `expectedCash` | `(meetingId: Id): number` | Cash the meeting should hold, from local events | Must equal the server's `summary.expected_cash` after sync (test) |

### 7.3 Results back into the screens

Each accepted event's `result` carries the same fields the online route returns: a turn's
`read_back`, a group transaction's status, a proposal's id and `status_line`. Screens listen to
the store (section 8), never to the outbox.

---

## 8. Stores: the one place screens get and change data

Screens call these functions and nothing else for data. Each function has an online
implementation, which A1 builds first, and a meeting-mode offline implementation (an event),
which A2 builds. All paths are under `/api/v1`; Appendix A gives every body. A1 built 8.1 to 8.4
in full and, of 8.5, the members, group and books calls today's screens use.

### 8.1 Session and setup (`store/session.ts`)

| Function | Screen | Online calls | Offline |
| --- | --- | --- | --- |
| `enrol(code, kind)` | shared/Enrol | `deviceKey.ensure`, then `POST /enrolments/redeem` (S4) | No |
| `signIn()` | app start | `POST /sessions/challenge`, then `deviceKey.sign`, then `POST /sessions` | No (offline uses the cached `me`) |
| `refresh()` | `api/client.ts` on a 401 | `POST /sessions/challenge`, then `POST /sessions/refresh` | No |
| `signOut()` | shared/Settings | `POST /sessions/end`; clear tokens | No |
| `me()` | app start | `GET /me` (S1); cached | The cache |
| `loadConfig()` | app start | `GET /config`, `GET /phrases`, `GET /voice/languages` | The cache |
| `consentNotice()` | shared/Consent | `GET /consent-notice` | The cache |

### 8.2 Meeting (`store/meeting.ts`): group phone

| Function | Screen | Online calls [built] | Offline event (Appendix B) |
| --- | --- | --- | --- |
| `plan()` | meeting/Home | `GET /meetings/plan?start&end`, `GET /meetings` | The cache |
| `startMeeting(date?)` | meeting/Home | `POST /meetings` with `{date?, start_new?}`, giving `MeetingOut` with `opening_proposal_id` (kind `meeting_open`, 3 signatures) | `meeting.started` |
| `openingStatus(m)` | meeting/Quorum | `GET /proposals/{opening_proposal_id}/status`, polled every 2 s | QR signatures go into `signature.offline` |
| `openWithTwo(reason)` | meeting/Quorum | `POST /meetings/{id}/open-with-reason` with `{reason}` (marked unverified) | `meeting.opened_with_reason` |
| `markAttendance(marks)` | meeting/Attendance | `POST /meetings/{id}/attendance/marks` with `{marks: [{member_id, present, late?, reason?}]}` | `attendance.marked` |
| `agenda()` | meeting/Agenda | `GET /meetings/{id}/agenda` | The snapshot's dues |
| `startTurn(memberId, paidBy?)` | meeting/Turn | `POST /meetings/{id}/turns` with `{member_id, paid_by_member_id?}`, giving `TurnOut` (`dues.line` is spoken) | `turn.started` (dues from the cache) |
| `understand(expect, alternatives, memberId?)` | meeting/Turn and others | `POST /understand` with `{meeting_id, member_id?, expect, alternatives, source}`, giving `UnderstandOut` | `parseLocal` (section 9), no event |
| `recordTurn(turnId, amounts, heard)` | meeting/Turn | `POST /turns/{id}/record` with `{savings, repayment, fine, transcript, alternatives, confidence, source}`, giving `TransactionOut` (`read_back`, `split`, `unusual`, `shortfall_line`) | `turn.recorded`; the read-back comes from `readbackLocal` |
| `confirmTurn(turnId, said)` | meeting/Turn | `POST /turns/{id}/confirm` with `{said}`, giving `ConfirmOut` (`line`) | `turn.confirmed` |
| `correctTurn(turnId, field, amount, reason?)` | meeting/Turn | `POST /turns/{id}/correct` (before "haan" it replaces; after it, a `correction` proposal) | `turn.corrected` |
| `addGroupMoney(kind, amount, …)` | meeting/GroupMoney | `POST /meetings/{id}/group-transactions` with `{kind, amount, interest?, mode, institution?, reference?, purpose?}`, then `POST /group-transactions/{row}/confirm` with `{said}`. Money in posts; money out becomes a `group_payment` proposal (2 signatures). | `group_transaction.added`, `group_transaction.answered` |
| `bankMoney(accountId, kind, amount, …)` | meeting/GroupMoney | `POST /bank/transactions`, then `POST /bank/transactions/{id}/answer` with `{said}` | `bank_transaction.recorded`, `bank_transaction.answered` |
| `requestLoan(memberId, …)` | meeting/Requests | `POST /loans/requests` with `{member_id, amount, purpose, period_months, category, valid_until, utterance}`, then `POST /loans/requests/{id}/answer` with `{said}` | `loan_request.made`, `loan_request.answered` |
| `appraise(requestId)` | meeting/Requests | `POST /loans/requests/{id}/appraise` (every check comes with a `line`) | Online only. Offline says "appraisal after sync" and records the decision. |
| `decide(requestId, decision, yes, no, abstain)` | meeting/Requests | `POST /loans/requests/{id}/decision` | `loan_request.decided` |
| `proposeDisbursement(requestId, fundSource)` | meeting/Requests | `POST /loans/requests/{id}/disbursement`, giving a `loan` proposal (2, or 3 at the large-loan limit; her consent) | `loan.disbursement_requested` |
| `requestWithdrawal(memberId, amount, type)` | meeting/Requests | `POST /meetings/{id}/withdrawals` (S5, built) | `withdrawal.requested` |
| `countCash(notes, reason?)` | meeting/CashCount | `POST /meetings/{id}/cash-count` with `{counted?, notes?: {"500": 3, ..., "coins": 40}, reason?}`, giving `CashCountOut` | `cash.counted`, compared with `expectedCash` |
| `summary()` | meeting/Close | `GET /meetings/{id}/summary`, `GET /meetings/{id}/totals` | Local totals |
| `close()` | meeting/Close | `POST /meetings/{id}/close`, giving `CloseOut` | `meeting.closed` |
| `requestSeal()` | meeting/Close | `POST /meetings/{id}/seal`, giving a `meeting_seal` proposal (3) | `meeting.seal_requested` |
| Notes: `dictate`, `addUtterance`, `draftNotes`, `approveSection`, `correctItem`, `approveNotes` | meeting/Notes | Today's notes routes (Appendix A, `notes.py`, `utterances.py`, `speech.py`) | `utterance.recorded`. Drafting is online only (Gemini or the template). |

### 8.3 Approvals (`store/approvals.ts`): her phone and the group phone

| Function | Screen | Online calls | Offline |
| --- | --- | --- | --- |
| `mine()` | me/Approvals | `GET /proposals/mine`, giving `InvolvedOut[]` (`{proposal, as}`) | The cache |
| `status(id)` | both | `GET /proposals/{id}/status`, giving `StatusOut` (`approvals`, `left`, `needs_consent`, `line`, `expires_at`) | The cache |
| `why(id)` | both ("kyun?") | `GET /proposals/{id}/why` | The cache |
| `sign(id, decision, reason?)` | me/Approvals | `native.signWithFingerprint` | `native.signOffline`, then a QR back to the group phone |
| `consent(id, said)` | the member's turn, or her phone | `POST /proposals/{id}/consent` with `{said}` | `proposal.consented` |
| `cancel(id)` | requester | `POST /proposals/{id}/cancel` | No |
| `retry(id)` | group phone | `POST /proposals/{id}/execute` (an approved one that waited) | No |
| `pause(reason)`, `resume()` | me/Approvals (office bearers) | `POST /money/pause`, `POST /money/resume` | No |

### 8.4 Her space (`store/me.ts`): her phone

| Function | Screen | Online calls | Notes |
| --- | --- | --- | --- |
| `myPosition()` | me/Khata | `GET /ledger/positions/{me.member_id}` (savings by type, loan, dividend, interest and fines due) | Cached; labelled "as of last sync" |
| `sayBalance(kind)` | me/Khata | `GET /members/{id}/balance?kind=` gives the `line` to speak | |
| `myLoans()` | me/Loan | `GET /loans?member_id=`, `GET /loans/{id}` (schedule versions, instalments paid), `GET /loans/{id}/overdue` | |
| `payByUpi(amount, purpose)` | me/Pay | `POST /bank/upi-requests` gives a `upi://` link; the phone draws the QR or opens a UPI app | Her "haan" on the matched credit: `POST /bank/upi-requests/{id}/answer` |
| `myConsents()` | me/Privacy | `GET /members/{id}/consents`, `POST .../consents`, `POST .../consents/{purpose}/withdraw` | |
| `ask(question)` | me/AskSakhi | `POST /assistant/ask`, then `POST /assistant/actions/{id}/answer` | Online only; it only drafts proposals |
| `goals`, `schemes`, `income`, `messages` | me/... | [blocked] `planner`, `livelihoods`, `notify` | Hidden |

### 8.5 Console (`store/console/*`): browser

| Area | Calls (Appendix A) |
| --- | --- |
| Members and profiles | `POST /members`, `DELETE /members/{id}`, `GET/PATCH /members/{id}/profile`, `POST .../status`, `.../name-variants`, `.../lokos-code` |
| Group profile and bylaws | `POST /groups`, `GET/PATCH /groups/{id}`, `/versions`, `/submit`, `/rejection`, `/lokos-code`, `/parent`, `GET/POST /groups/{id}/bylaws`, `GET /groups/{id}/bylaws/on?day=`, `GET /locations` |
| People, roles, phones | `POST /people`, `POST /people/{id}/roles`, `POST /roles/{id}/end`, `GET /roles`, `POST/GET /devices`, `POST /devices/{id}/revocations`, `POST /recoveries`, `GET /recoveries/{id}`, `POST /recoveries/{id}/finish`, `PUT /office-bearers`, `POST /office-bearers/proposals` |
| Cut-off | `POST /cutoff-sheets`, `GET /cutoff-sheets/{id}`, `POST .../rows/{row}/confirm`, `.../submit`, `.../cancel` |
| Bank | `GET /bank/accounts`, `POST /groups/{id}/bank-accounts`, `POST /bank-accounts/{id}/primary`, `PUT /bank-accounts/{id}/upi`, `POST /bank/accounts/{id}/passbook` (photo) or `/passbook-text`, `POST /bank/rows/{id}/answer`, `POST /bank/accounts/{id}/statement` (CSV), `GET .../rows`, `POST .../reconcile`, `POST .../balance-check`, `GET /bank/tasks`, `POST /bank/tasks/{id}/done` |
| Books | `GET /ledger/accounts`, `/cash-book`, `/bank-book`, `/loan-ledger`, `/general-ledger`, `/trial-balance`, `/receipts-and-payments`, `/income-and-expenditure`, `/balance-sheet`, `GET /ledger/entries`, `GET /books/check`, `POST /corrections` |
| Year end | `GET/POST /ledger/periods`, `POST /ledger/share-out`, `POST /members/{id}/settlement` |
| Loans admin | `GET /loans/products`, `/credit-plan`, `POST /loans/schedule-preview`, `POST /loans/{id}/reschedule`, `/close`, `/write-off`, `GET/POST /group-loans`, `/dues`, `/subvention`, `POST /group-loans/{id}/answer`, `/repayment`, `GET .../cash-credit` |
| LokOS exports | `GET /lokos/cutoff.xlsx?on=`, `GET /lokos/meetings/{id}.xlsx`, `GET /lokos/profiles.xlsx` (`manage_people`). On Android, save with the Filesystem API and offer Share. |

---

## 9. Voice on the phone (`voice/`)

The parser and read-back were built in A3 (11 December 2026): `voice/parse/` (normalize, numbers,
amounts, intents, classify, names, with difflib's similarity ported step for step),
`voice/readback.ts` (`toWords`, `formatRupees`, `dateLine`, `say`, `heardAmounts`, `readBack`,
`readBackRequest`) and `voice/understand.ts` (`understandLocal`, the offline `POST /understand`,
with the kisht rules `paymentFromTotal`, `normalisePayment` and `unusualReasons`). The server writes
what the phone needs with `python -m app.voice.phone_fixtures`: `voice/lang/hi/lexicon.json`, the
phrases the parser speaks, and the fixtures `readback.json` and `parse.json` (every corpus sentence,
every recorded utterance and about 150 edge cases, with the server's answers). `src/voice/parity.test.ts`
fails on any answer that differs, and `tests/voice/test_phone_fixtures.py` when the files are stale.
Not yet: the Gemini draft for an unclear payment (online only), and `understandLocal` for amounts
needs her loan and the interest due, which the snapshot does not carry yet (the store wiring adds them).

| Function | Job | Rules |
| --- | --- | --- |
| `listen(expect, timeoutMs)` [app: to build] | Turn her speech into `Alternative[]` (`{text, confidence}`) | Order: on-device sherpa-onnx with VAD (A6); if confidence is under 0.6 and online, send the clip to `POST /api/stt`; then the keypad. The mic opens 330 ms after speaking ends (`MIC_DELAY_MS`), so it never hears itself. Listening times come from `flow/states.ts`. |
| `speak(line)` [built; Android TextToSpeech added in A6] | Say a `Line` | Order: a cached clip of a fixed line (by phrase key and its arguments' hash); then Android `TextToSpeech` (Hindi voice installed?); then `POST /api/tts` when online. One utterance at a time; "phir se" repeats the last. |
| `parseLocal(expect, alternatives)` [app: built in A3 as `understandLocal`] | The offline `understand`: amounts, numbers, yes/no, field names, member names, intents | A TypeScript port of `backend/app/voice/parse/` (numbers, amounts, intents, names, normalize, classify), with the same lexicon (`backend/app/voice/lang/hi/lexicon.json`, copied at build time). It returns the same shape as `UnderstandOut`. |
| `readbackLocal(kind, values)` [app: built in A3 as `readBack`, `readBackRequest` and `heardAmounts`] | The read-back sentence for a turn, group money or a request, offline | A port of `backend/app/voice/readback.py` and the phrase templates. Number words in Devanagari ("पाँच सौ पचास"). The same input gives exactly the server's `read_back`. |
| `numberWords`, `formatRupees` [built in A3: `toWords`, `formatRupees`] | Words and Indian grouping (₹1,25,000) | Shared by readback and screens |
| `matchName(text)` [built in A3: `matchMember`, with `NameIndex` and `personOf`] | Whose turn, from a spoken name | Uses `directory` entries and their `variants` |

**Speaking on the phone (A6, part 1, 11 December 2026).** `SpeechPlugin.java` (`Speech`) is
Android's own TextToSpeech with on-device Hindi voices only: a voice that needs the network is never
listed or used, since a line can carry her balance (rule 6). `voice/engineSpeaker.ts` is the
`Speaker` over it (India's Hindi first, then the engine's quality; her choice is remembered; no voice
means the line on screen and a chime), and `store/speech.ts` `createSpeaker()` picks it on Android
and the browser's voices elsewhere. With no Hindi voice, Settings offers the engine's download
screen (`installVoice`); after one download it works offline. `SpeechTest.java` lists the phone's
Hindi voices and checks none we use needs the network. Not yet: cached clips of fixed lines,
`POST /api/tts` as a last resort, and listening (below).

**Listening on the phone (A6, part 2): waiting for a model choice.** sherpa-onnx has an official
Android library (`com.k2fsa.sherpa.onnx:sherpa-onnx-android` on Maven Central) and an official
voice-activity model (Silero), but no official Hindi recogniser. The community models differ in
size, quality and licence (a 358 MB Whisper-small for Hindi; a 26M-parameter streaming Zipformer
for Hindi and three other languages; others), so one has to be measured on our Hindi recordings
before it is relied on (decision D8). For now indic-lekhan is chosen and downloaded:
`models/fetch.sh` fetches it at one revision and checks `models/SHA256SUMS`; the files are not
in git. Still to build: the `Sherpa` plugin over it, and the phone fetching each language's model
once from our own server (which waits for hosting).

**The shared corpus is the acceptance test.** Two parts must pass:

- `parseLocal` must pass `backend/tests/fixtures/voice/hi/corpus.json` (numbers, fractions,
  amounts, names, intents) at the same bar as the server: 0.95 in each category (as in
  `tests/voice/test_corpus.py`). It must also pass `backend/tests/fixtures/utterances.json`.
- `readbackLocal` must produce exactly the server's string for every case in a new fixture file,
  `backend/tests/fixtures/voice/hi/readback.json`. The server generates that file, so the two can
  never drift.

**Server referee [server: built].** At sync, the server re-parses each `turn.recorded` transcript
(`meetings.referee`) and compares it with the amounts the phone recorded. A mismatch does not
refuse the event: her "haan" was to the amounts read back, so those amounts stand.

- **Marks.** The turn is marked `amounts_differ` when the server reads other amounts. It is
  marked `not_understood` when the server reads no amounts at all.
- **Compared how.** Both sides go through the same normalising, so a kisht above her loan
  that moved to bachat still counts as agreement. A total with no split ("paanch sau") is
  compared as a total, because the phone asked her how it splits.
- **Not judged.** A turn with `source: "keypad"`, or with no words, is not re-read. The phone
  must send the recogniser's name as `source` whenever the amounts came from her voice.
- **What the phone hears back.** The event's result carries `recheck`: the mark, or `null`.
- **How it reaches the bookkeeper.** The mark shows in `GET /api/turns/{id}` and in the change
  feed (entity `turn`). `GET /api/rechecks` (`see_books`) lists confirmed turns still marked,
  with what she said "haan" to, what the server read, and a line to speak.
- **Clearing.** A bookkeeper or office bearer listens to her or checks the paper, then calls
  `POST /api/turns/{id}/recheck/clear` with a note. A wrong amount is fixed with the usual
  correction, which the office bearers sign.
- **Her own fix.** A correction before "haan" drops the mark, because she fixed the amount
  herself.
- **Online.** The referee runs only on synced turns. Online, the server's own parser
  (`POST /api/understand`) already read her words.

---

## 10. Flow machines (`flow/`)

Every machine follows today's `flow/machine.ts` pattern:

- a pure reducer `(state, event) -> state`;
- `state.effect` says the next side effect (speak, listen, call the store, show a QR, finish);
- effects carry a `seq`, so late replies are ignored;
- a `use<Name>Flow` hook runs the effects;
- a Vitest file tests each transition.

| Machine | States | Events | Effects |
| --- | --- | --- | --- |
| `turnMachine` [built] | `ask`, `confirm_guess`, `readback`, `which_field`, `correct_amount`, `keypad`, `done` | `START`, `HEARD`, `UNDERSTOOD`, `TX_READY`, `CONFIRMED`, `TAP_YES/NO`, `KEYPAD_SUBMIT`, ... | It already exists. Change `create`/`confirm`/`correct` to the store's `recordTurn`/`confirmTurn`/`correctTurn`, and speak the turn's `dues.line` at `START`. |
| `quorumMachine` | `waiting(0..3)`, `two_with_reason`, `open`, `offline_qr` | `STATUS(n)`, `QR_SCANNED(sig)`, `REASON_HEARD`, `TIMEOUT` | Poll `openingStatus`; show the QR; `openWithTwo` |
| `attendanceMachine` | `calling(member i)`, `done` | `HEARD_PRESENT`, `TAP(member)`, `REASON_HEARD` | `markAttendance` in batches |
| `requestMachine` | `ask_amount`, `ask_purpose`, `ask_period`, `readback`, `appraising`, `group_vote`, `decided`, `proposed` | `UNDERSTOOD`, `YES/NO`, `APPRAISAL(lines)`, `TALLY(y,n,a)` | `requestLoan`, `appraise`, `decide`, `proposeDisbursement` |
| `groupMoneyMachine` | `pick_kind`, `ask_amount`, `ask_details`, `readback`, `posted` \| `waiting_signatures` | `UNDERSTOOD`, `YES/NO` | `addGroupMoney` |
| `cashCountMachine` [built, grows] | `counting`, `compare`, `explain`, `ok` | `NOTES(counts)`, `HEARD_TOTAL`, `REASON_HEARD` | `countCash` |
| `closeMachine` | `checking`, `waiting_proposals`, `closed` | `SUMMARY`, `PROPOSAL_DONE` | `summary`, `close` |
| `sealMachine` | `requested`, `waiting(0..3)`, `sealed`, `offline_qr` | `STATUS(n)`, `QR_SCANNED` | `requestSeal`, poll the status |
| `approvalMachine` (her phone) [built, grows] | `listing`, `reading_back`, `asking_haan`, `fingerprint`, `asking_reason`, `done` | `PICK`, `YES/NO`, `SIGNED`, `FAILED` | `speak(read_back)`, `sign` |
| `offlineApprovalMachine` (both phones) | Group phone: `show_request_qr`, `scan_answer`, `have(n)`. Her phone: `scan_request`, `reading_back`, `fingerprint`, `show_answer_qr` | `SCANNED`, `YES/NO`, `SIGNED` | `qr.show`, `qr.scan`, `signOffline`, `appendEvent('signature.offline')` |

---

## 11. Screens and their workflows

Every screen uses the spec's frame:

- a status strip at the top (meeting, sync state, who is speaking);
- the main content;
- one big action at the bottom;
- a fixed bottom row: mic, help, back. These never move.

Each screen speaks its main point on open. Touch targets are at least 56 dp. Text is at least
18 sp, and amounts at least 32 sp.

### 11.1 Group phone (`screens/meeting/`)

| Screen | Today's file | What she hears and sees | Calls (section 8.2) | Done when |
| --- | --- | --- | --- | --- |
| Home | `Home.tsx` | Next planned date, last seal, sync state and a "needs attention" count; one button, "baithak shuru" | `plan`, `startMeeting` | Starting works online and offline; a second phone sees the meeting as read-only |
| Quorum | `Quorum.tsx` | Three rings fill as office bearers sign on their own phones; offline, "QR dikhaiye" | `openingStatus`, `openWithTwo`, `offlineApprovalMachine` | Opens with 3 online, with 3 by QR, or with 2 plus a spoken reason |
| Attendance | `Attendance.tsx` | Photo tiles; tap, or say "haazir"; absent members dimmed with a house icon; a reason asked for each absence | `markAttendance` | All marks reach the server once |
| Agenda | new | Today's dues in total, requests waiting and reminders, read aloud | `agenda` | Same numbers as `GET /meetings/{id}/agenda` |
| Member grid | `MemberGrid.tsx` | Tiles with rings: empty, green (paid), amber (part-paid), yellow (recheck) | the caches | Ring state matches the server after sync |
| Turn | `Turn.tsx` | Her name and photo; her dues spoken (only to her, in her turn); she speaks; read-back; "haan" | `startTurn`, `understand`, `recordTurn`, `confirmTurn`, `correctTurn` | Section 12.3 works online, offline and with the keypad |
| Requests | new | Loan and withdrawal requests: read back, appraisal reasons spoken, the tally of hands | `requestLoan`, `appraise`, `decide`, `proposeDisbursement`, `requestWithdrawal` | A loan goes from request to proposal; her consent is asked |
| Group money | new | Kind (grant, receipt, expense, VO repayment, bank deposit or withdrawal), amount, read-back, "haan"; money out waits for signatures | `addGroupMoney`, `bankMoney` | Money in posts; money out shows "waiting for 2" |
| Cash count | `Summary.tsx` (part) | Note counter (500, 200, 100, 50, 20, 10, coins) that totals itself and speaks any difference | `countCash` | Matches, or the difference is explained by voice |
| Notes | `NotesScreen.tsx` | Today's notes, read section by section | notes calls | Unchanged behaviour |
| Close and seal | `Summary.tsx`, `Seal.tsx` | Totals read aloud, waiting proposals listed, then three fingerprints and a seal stamp | `summary`, `close`, `requestSeal` | Sealed online, or by QR offline after sync |
| Attention | new | Refused events in plain words, each with "kyun?" and what to do | `attention` table | Every refusal reaches an office bearer |
| Receipts | new | Each member's receipt spoken on the spot [blocked: WhatsApp] | none | |

### 11.2 Her phone (`screens/me/`)

**Built in A7, part 1 (11 December 2026):** `app/MeApp.tsx` with Khata, Loan, Approvals, Scan to
approve and Privacy, each in `components/PhoneFrame.tsx` (status strip; the screen; one big
action; a fixed row of mic, help and back; the help line is spoken when the screen opens). What
each number says is `flow/myBooks.ts` (tested), from new `me_` phrases in the server's phrase file.
Approvals use `SignPanel` with `only` set to her, so she signs only as herself. With no network
Khata and Loan show the last answer this phone had, kept in memory only (never written to the
phone), marked "as of last sync". A loan carried over from the paper books (an opening balance) has
no schedule in the app, so Loan shows it as "purane hisaab ka loan" (`openingLoan`). An office bearer
without a passkey on this phone is offered "Apna angootha jodiye" on Approvals. Looked at on the
vivo phone against a local server: Khata, Loan, Approvals, Privacy, and the passkey prompt (Android's
own sheet opened; not completed, since it would save a passkey to the phone owner's Google account
for a `localhost` site). Not yet: `FLAG_SECURE` (A8), the mic (on-device listening, A6),
Pay by UPI, Ask Sakhi, and Language and voice (part 2).

| Screen | What she hears and sees | Calls (section 8.4, 8.3) | Notes |
| --- | --- | --- | --- |
| Khata | Savings by type, loan, next due; tap any number to hear it | `myPosition`, `sayBalance` | `FLAG_SECURE`; "as of last sync" |
| Loan | Schedule, next instalment, amount left, days late if any | `myLoans` | |
| Approvals (office bearers) | Each proposal read aloud, then "haan" or "nahi", then her fingerprint; "kyun?" | `mine`, `status`, `why`, `sign` | Poll every 20 s while open (S6) |
| Scan to approve | Offline approval: scan, hear, fingerprint, show the answer QR | `offlineApprovalMachine` | |
| Pay by UPI | Amount by voice, a UPI link or QR, then "haan" when the credit is matched | `payByUpi` | Only where the bank gave the account a UPI address |
| Privacy | What is shared, consent by purpose, withdraw | `myConsents` | |
| Ask Sakhi | Hold to ask | `ask` | Online only |
| Language and voice | Language, voice speed, text size | local settings | |
| Goals, Schemes, Income, Messages | [blocked] | none | Hidden |

### 11.3 Console (`screens/console/`): browser first

| Who | Screens | Calls |
| --- | --- | --- |
| Bookkeeper | Meetings (list, totals, exports), corrections waiting, bank (rows, reconcile, tasks, passbook review), books and statements, loans admin, LokOS exports | Section 8.5 |
| CRP | Her groups, new group and bylaws, members and profiles, cut-off import (row by row read-back, then submit), phones and recoveries, bank accounts | Section 8.5 |

`Members.tsx`, `Setup.tsx`, `Ledger.tsx`, `OfficeBearers.tsx` and `Settings.tsx` move here and
switch to the generated client.

---

## 12. End-to-end workflows

Each is a sequence the app must support exactly. "(Q)" marks a QR step used when offline.

### 12.1 A new phone

1. A CRP makes an enrolment code on the console (S4): `POST /api/enrolments`.
2. On the new phone: `deviceKey.ensure`, then she types or says the code, then
   `POST /api/enrolments/redeem` with `{code, public_key, kind}`.
3. `signIn` (section 3.1), then `GET /api/me`, then `loadSnapshot` (a group phone), or
   `myPosition` (her phone).
4. On her phone, if she is an office bearer: `registerPasskey`. Her fingerprint is now her
   signature.
5. She hears the consent notice (`GET /api/consent-notice`); her "haan" is recorded through the
   console's `POST /members/{id}/consents`.

### 12.2 A meeting day, online

1. **Start.** Home, then `startMeeting`. The server makes the meeting (`opening`) and a
   `meeting_open` proposal.
2. **Quorum.** Each office bearer's phone shows the request (`mine`), reads it back and signs
   (`sign`). The group phone polls `openingStatus` until it is `executed`, and the meeting is
   `open`.
3. **Attendance.** `markAttendance`.
4. **Agenda.** `agenda`, read aloud.
5. **Turns.** For each present member, section 12.3.
6. **Requests.** Section 12.5.
7. **Group money.** `addGroupMoney` or `bankMoney`. Money out becomes a proposal; office bearers
   sign on their phones.
8. **Cash count.** `countCash`. On a mismatch, a recount or a spoken reason.
9. **Close.** `close`, once no proposal is waiting.
10. **Seal.** `requestSeal`, then three signatures; the meeting is `sealed`. "Hisaab jaanchiye"
    (`GET /api/books/check`) passes.

### 12.3 One member's turn

1. `startTurn(memberId)` gives `TurnOut.dues.line`. It is spoken in her turn only: "Sunita didi,
   aaj aapki bachat sau rupaye hai...".
2. `listen("amounts")`, then `understand` (online) or `parseLocal` (offline).
3. If unsure (`result` is not `clear`): "maine shayad ___ suna?", answered by yes or no.
4. `recordTurn` gives `read_back`: "बचत सौ, किस्त पाँच सौ। सही है?".
5. "haan": `confirmTurn(said)`. The member tile turns green, the coin drops and the "saved" chime
   plays.
6. "nahi": `which_field`, then `correct_amount`, then `correctTurn`, and back to step 4.
7. After three failed tries, or noise twice: the keypad. After three, the tile is "recheck" and
   the bookkeeper moves on.
8. Offline, the same steps write `turn.started`, `turn.recorded` and `turn.confirmed` (or
   `turn.corrected`), and `readbackLocal` makes the line.

### 12.4 A meeting day in airplane mode, then sync (the stage's acceptance test)

1. The group phone has a snapshot from its last sync (dues for today, directory, bylaws).
2. **Start.** `startMeeting` appends `meeting.started`, and this phone takes the meeting lock.
3. **Quorum (Q).** The group phone shows the request QR (subject: the `meeting.started` event's
   hash). Each office bearer scans it on her phone, hears it, touches her fingerprint and shows
   her answer QR. The group phone scans it and appends `signature.offline`. With three, the
   meeting shows as "open, waiting for check".
4. **The meeting.** Attendance, turns, group money and requests are all events. Money going out
   collects signatures by (Q) and shows as "approved, waiting for check".
5. **Count and close.** The cash count is checked against `expectedCash`; `meeting.closed`.
6. **Seal (Q).** `meeting.seal_requested`, then three (Q) signatures.
7. **Back online.** `flushOutbox`. The server applies each event once, in order, verifies every
   offline signature and posts money only after that. Each result comes back. `pullChanges`
   then updates the caches.
8. **Refusals.** A refused event (an offline signature too old, a member who had left) appears
   under Attendance with its reason and "kyun?"; office bearers decide what to redo.
9. **The test.** Run the same meeting twice, once online and once in airplane mode then synced.
   The journal totals, positions and seal totals are identical. Then send the whole batch again:
   every answer is `duplicate`, and the books do not change.

### 12.5 A loan, from request to money

1. **Request.** `requestLoan`, then read back, then her "haan" (`loan_request.answered`).
2. **Appraisal.** `appraise` (online): each check is spoken. Offline, it says "jaanch sync ke
   baad" ("checked after sync").
3. **Decision.** The group votes; `decide(yes, no, abstain)` is read back.
4. **Proposal.** `proposeDisbursement` makes a `loan` proposal: her consent (`consent`), then two
   office bearers, or three at or above the bylaws' `large_loan_from`.
5. **Money.** When signed, the server pays it out of cash or the bank, and her schedule exists.
   On her phone, the loan screen shows it.

### 12.6 An office bearer approves on her own phone (online)

1. **Notice.** Her phone polls `mine` and chimes "needs attention".
2. **Read-back.** She opens Approvals: `proposal.read_back` is spoken; "kyun?" plays `why`.
3. **"haan".** `signWithFingerprint(id, "approve")`, then the fingerprint, then `StatusOut.line`
   is spoken: "do mein se ek ho gaya" ("one of two done").
4. **"nahi".** She is asked for her reason by voice, then `sign(id, "reject", reason)`.

### 12.7 A correction after "haan"

1. **The ask.** On the group phone, before the seal, `correctTurn` after "haan" creates a
   `correction` proposal (2 signatures). The original entry stays; when it executes, a reversal
   and a new entry post.
2. **After the seal.** Only the console, through `POST /api/corrections`, again with 2 signatures.

### 12.8 A lost phone

1. **Report it.** The console calls `POST /api/recoveries`, and two office bearers plus the CRP
   sign.
2. **Revoke.** The old device and its passkeys are revoked; its unsent events are lost (D5).
3. **New phone.** `POST /api/recoveries/{id}/finish` binds it, then `registerPasskey` again.

### 12.9 Bringing in a group with paper books (CRP, console)

1. `POST /api/cutoff-sheets`, then each row read back and confirmed (`.../rows/{n}/confirm`),
   then `submit`.
2. The CRP and two office bearers sign; the opening entries post in a closed cut-off meeting.
   Office bearers then seal that meeting.
3. `GET /api/lokos/cutoff.xlsx` gives the LokOS workbook with the same totals.

---

## 13. Errors, retries and what she hears

**Every error comes in one shape.**

```json
{"error": {"code": "turn_member_absent", "message": "...", "speak": "...", "show": "..."}}
```

`api/errors.ts` turns it into `ApiError`; screens speak `speak` and show `show`. They never show
`message`, which is for logs.

| Status | Meaning | The app does |
| --- | --- | --- |
| `0` (no network) | Offline | Meeting writes are already in the outbox. Reads use the cache with "pichhle sync tak". |
| `401` | Access token expired | `refresh()` once, then retry. If refresh fails, sign in again with the device key. If the device is revoked, show "yeh phone band kar diya gaya hai" ("this phone has been switched off"). |
| `403` | Not allowed for this role | Speak the line, then go back |
| `404` | Gone (deleted, or another group) | Refresh the cache |
| `409` | Wrong state (already decided, meeting not open, books sealed) | Speak the line and refresh the screen's data |
| `422` | Not understood, or refused by a rule (`above_limit`, bad amount) | Speak the line and ask again; the keypad after two tries |
| `503` | A provider is not running (speech, OCR, LLM) | Fall back (section 9) and say so once |

**Retry rules.**

- Writes made online carry the event id as an `Idempotency-Key` header (S5, built). The
  server keeps the answer per person and key for 24 hours and replays it with
  `Idempotent-Replayed: true`, so a retried tap never posts twice.
- Reads retry up to three times with backoff.
- Do not retry a 4xx.

**Logging.** Use no third-party crash reporter that sends data out of India. Logs on the phone
keep codes and ids, never a name next to an amount.

---

## 14. Security checklist for the app

This follows the spec and OWASP MASVS. Part A8 checks every line.

A4 (11 December 2026) did, and checked on the phone, the first two lines for the device key, the
secure store and the database, and `allowBackup="false"` (with data-extraction rules that keep
everything out of cloud backups and device transfers). Plugin logging is off. A8 still checks
every line.

- [ ] Device key, passkeys and the secure-store key live in the Android Keystore (StrongBox where
      present) and are not exportable.
- [ ] The SQLCipher database key comes from the secure store; nothing sensitive is in
      `localStorage`, `SharedPreferences` in the clear, or logs.
- [ ] The group phone never registers a passkey or signs a proposal (checked in the plugin, not
      only the UI).
- [ ] Certificate pinning through `network_security_config.xml`: the SPKI SHA-256 of the server
      key plus a backup pin, with cleartext traffic off.
- [ ] `FLAG_SECURE` is on for khata, turn, summary and console books.
- [ ] Every read-back finishes before her "haan" is accepted. A tap on "haan" counts only after
      the read-back was spoken or shown in full.
- [ ] `android:allowBackup="false"`; no data in external storage except a LokOS export she saves.
- [ ] The release build is minified, debugging is off, and the WebView is not debuggable.
- [ ] Play Integrity token sent at binding (`integrity_token`) once the server's checker is
      configured.
- [ ] Revoked device: on a `device_revoked` answer, wipe tokens and the database key.
- [ ] CI: an Android build, MobSF static scan, `npm audit`, and gitleaks over `frontend/android`.

---

## 15. Build plan: parts for agents

Server parts and app parts run in parallel where the arrows allow.

```
S1 roles + /me ─────────────┐
S5 contract + withdrawals ──┼─▶ A1 app restructure, generated client, store layer (online)
                            │        │
S2 sync ────────────────────┼────────┼─▶ A2 offline core (event log, outbox, pull)  ──┐
S3 offline signatures ──────┘        │                                                ├─▶ A7 screens ─▶ A8 hardening
A3 parseLocal + readbackLocal (no deps) ──────────────────────────────────────────────┤
S4 passkeys origin + enrolment ─▶ A4 Capacitor shell ─▶ A5 passkeys + QR ─────────────┤
                                       └─▶ A6 on-device voice ─────────────────────────┘
```

**What needs the person, not the agent.**

- A4 to A6 need Android Studio, with the SDK and an emulator (or a phone over USB), on the Mac.
- They also need one low-end Android phone (Android 9 or later, with a fingerprint sensor) for
  passkeys and voice.
- Hosting needs the production domain, `lekhasakhi.onera.in` (a DNS record at GoDaddy), to
  serve `assetlinks.json` over HTTPS.

| Part | Builds | Needs | Done when |
| --- | --- | --- | --- |
| **S1** Roles and `/me` (built) | Section 4, S1 | none | Built: role tests for member, bookkeeper, CRP and office bearer pass on every route; `GET /api/me`, `GET /api/group/totals` |
| **S2** Sync | Section 4, S2 and Appendix B; a migration for `device_event`, `change` and client ids | S1 | Section 4, S2 "Done when"; a whole meeting replayed from events equals the same meeting done online |
| **S3** Offline signatures | Section 4, S3; a migration for `offline_nonce` | S2 | Section 4, S3 "Done when" |
| **S4** Android passkeys and enrolment (built) | Settings, `assetlinks.json`, enrolment routes and migration | S1 | Built: a passkey with an `android:apk-key-hash:` origin counts only when its certificate is set; enrolment tests for single use, expiry, tries and the operator's first code |
| **S5** Contract (built) | `/api/v1`, `operation_id`s, response models, the CI drift check, the withdrawal route, the `Idempotency-Key` store | S1 | Built: generated types compile; both drift checks failed on purpose once |
| **A1** Restructure (built) | The section 5.1 folders, the generated client, the token-aware `api/client.ts`, the `store/` online implementations of section 8, the turn machine moved to `/api/turns/*`, routing by mode | S1, S5 | `npm test && npm run build` pass; the browser app runs a full meeting on the new routes; no screen calls `fetch` |
| **A2** Offline core (built) | Section 7, with a storage interface (in-memory for Vitest, SQLCipher in A4) and canonical JSON and hash fixtures shared with the server | S2, A1 | Built (see section 7 for what waits for A3 and A4). Vitest: an offline meeting is appended, flushed to a test server (CI starts the backend) and gives the same books as online; a repeat flush is all `duplicate` |
| **A3** Local parser and read-back (built) | Section 9, `voice/parse/` and `voice/readback/` in TS, plus the server-generated `readback.json` | none | Built: corpus at 0.95 or better in each category, and every parse and read-back answer identical to the server's fixtures |
| **A4** Android shell (built) | `android/`, Capacitor config, `DeviceKey` and `SecureStore` plugins, SQLCipher, enrolment and sign-in screens | S4, A1 | Built and checked on a vivo phone (Android 14): enrolled as the group phone, signed in with the Keystore key, Home from the snapshot, Home again after a restart with no server, a meeting started (its event signed in DER and accepted); the database file is ciphertext and a wrong key cannot open it |
| **A5** Passkeys and QR (QR built; passkeys wait for hosting) | `Passkeys` plugin, `signWithFingerprint`, `signOffline`, `qr.show`, `qr.scan`, `offlineApprovalMachine` | S3, S4, A4 | QR built: three sign by QR with no network (software passkey) and a real server accepts them on sync (`live-sync.sh`); ML Kit reads a full frame on the phone. Waiting: an office bearer signing with her phone's passkey, online and by QR (section 6.3) |
| **A6** On-device voice (Android TTS built; listening waits for D8) | `Sherpa` plugin (VAD and ASR), model download per language, cached clips, Android TTS | A3, A4 | A turn in airplane mode by voice; read-back starts within 1.5 s on the test phone |
| **A7** Screens | Section 11, one screen per sub-part; each with its machine and tests | A1 (online), A2 (offline) | Each screen's "Done when"; stage acceptance, section 12.4 |
| **A8** Hardening | Section 14 checklist, CI Android build, MobSF | all | Checklist ticked; CI green |

**Instructions to paste into each agent's task.**

> You are building part `<X>` of docs/ANDROID_APP.md for Lekha Sakhi. First read CLAUDE.md,
> sections 1 to 3 of docs/ANDROID_APP.md, and the sections your part names. Then read the code
> you will touch. Keep to CLAUDE.md's rules:
>
> - whole-rupee integers;
> - ULIDs;
> - India time;
> - `fail(code, phrase_key)` with Devanagari phrases;
> - one Alembic migration per schema change;
> - no new dependency without a reason, pinned exactly;
> - no secrets in the repo.
>
> Write tests first for every function in your part's table. Run
> `cd backend && python -m pytest -q` and `cd frontend && npm test && npm run build` before
> saying you are done. Report what you built in the part's own terms, and every gap.

---

## 16. Open decisions

Each needs a person's answer before its part starts. The recommended choice is first.

| # | Question | Options | Affects |
| --- | --- | --- | --- |
| D1 | How does the first phone bind, and how does the console sign in? | **Taken: (a).** (a) Enrolment codes from an admin or CRP (S4), and console sign-in by passkey on the laptop (WebAuthn, new `POST /api/sessions/passkey`). (b) A QR from an already-signed-in phone. | S4, A4, console |
| D2 | What does an offline signature sign? | **Taken: (a).** (a) The request event's hash (S3). (b) The proposal's payload hash, computed on the phone the server's way (fragile). | S3, A5 |
| D3 | Passkeys on Android | **Taken: (a).** (a) Native Credential Manager through our plugin, with the server accepting the `android:apk-key-hash:` origin. (b) WebView WebAuthn (`androidx.webkit`) with Capacitor's hostname set to the real domain. | S4, A5 |
| D4 | How long may an offline approval wait for sync? | **Taken: 72 hours.** 72 hours (recommended), 24 hours, or 7 days (the `withdrawal` rule's own lifetime) | S3 |
| D5 | What happens to unsent events on a lost phone? | (a) They are lost; the meeting is re-entered from paper. (b) An encrypted backup to her own Google account (adds risk) | A2, recovery |
| D6 | What may a member see of the group? | (a) Group totals and meeting list, never another member's balance. (b) Also the member list with no amounts | S1, me/ |
| D7 | Minimum Android version | 9 (spec). Check passkeys through Play services on the test phone; if they fail, raise the minimum to 10. | A4 |
| D8 | Which Hindi model listens on the phone? | **Taken for now:** indic-lekhan, the streaming Zipformer, 320 ms, int8 (about 28 MB, CC BY 4.0; `models/README.md`). Chosen on 11 December 2026 without our own measurement; still to do: measure it on recorded turns for amount accuracy and speed on the test phone, against Shruti-ONNX (Apache-2.0) and Whisper-small Hindi (358 MB) | A6 |

---

## Appendix A: every API endpoint today

Generated on 10 December 2026 by `cd backend && python -m app.contract --appendix`, from the
server's OpenAPI document (`frontend/src/api/openapi.json`) and `routes/access.py`. Regenerate it
that way instead of editing it by hand.

- **Path:** every route is under `/api/v1`, the contract (S5). The web app still calls the same
  routes under `/api`, which the document leaves out. The app calls each route by its
  `operationId`, `<module>_<function>` (for example `meetings_withdrawal`).
- **Who:** the action `backend/app/routes/access.py` checks for the route (S1):
  `run_meeting`, `manage_people`, `see_books` or `read_group`, as `identity.roles.PERMISSIONS`
  defines them. "or her own" means a member may also call it about herself. "signed in" means
  anyone signed in (nothing of a group's, or the route checks for itself). "admin (local only)"
  means only the development user on localhost. "no token (open)" means health and sign-in only.
- **Body:** the request model and its fields; `?` marks optional.
- **Returns:** the response model, typed for every route (S5); its fields are in
  `frontend/src/api/schema.d.ts`. "file" names a download's content type.
- **Writes** (POST, PUT, PATCH, DELETE) accept an `Idempotency-Key` header (S5).

### `routes/assistant.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `POST /api/v1/assistant/actions/{action_id}/answer` | run_meeting or her own |  | `ActionAnswerIn` {alternatives?: str[], decision?: yes\|no \| null, text?: str} | ActionAnswerOut |
| `POST /api/v1/assistant/ask` | run_meeting |  | `AskIn` {alternatives?: str[], context_member_id?: str \| null, meeting_id?: str \| null, question: str} | AskOut |

### `routes/bank.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/bank/accounts/{account_id}/rows` | see_books | status? |  | StatementRowOut[] |
| `GET /api/v1/bank/accounts` | see_books |  |  | BankAccountBalanceOut[] |
| `GET /api/v1/bank/tasks` | see_books | status? |  | BankTaskOut[] |
| `GET /api/v1/bank/transactions` | see_books | account_id? |  | BankTransactionOut[] |
| `GET /api/v1/bank/upi-requests` | see_books or her own | member_id? |  | UpiRequestOut[] |
| `POST /api/v1/bank/accounts/{account_id}/balance-check` | run_meeting |  | `BalanceIn` {on?: str \| null, stated: int} | BalanceCheckOut |
| `POST /api/v1/bank/accounts/{account_id}/passbook-text` | run_meeting |  | `TextIn` {text: str} | ScannedOut |
| `POST /api/v1/bank/accounts/{account_id}/passbook` | run_meeting |  | multipart: photo: str | ScannedOut |
| `POST /api/v1/bank/accounts/{account_id}/reconcile` | run_meeting |  | `app__routes__bank__PeriodIn` {end: str, start: str} | ReconciliationOut |
| `POST /api/v1/bank/accounts/{account_id}/statement` | run_meeting |  | multipart: file: str | StatementImportOut |
| `POST /api/v1/bank/rows/{row_id}/answer` | run_meeting |  | `RowAnswerIn` {direction?: str \| null, said: str} | StatementRowOut |
| `POST /api/v1/bank/tasks/{task_id}/done` | run_meeting |  | `TaskDoneIn` {note: str} | BankTaskOut |
| `POST /api/v1/bank/transactions/{row_id}/answer` | run_meeting |  | `AnswerIn` {said: str} | BankTransactionOut |
| `POST /api/v1/bank/transactions` | run_meeting |  | `TransactionIn` {account_id: str, amount: int, cheque_no?: str, kind: str, meeting_id?: str \| null, mode?: str, reference?: str, to_account_id?: str \| null, value_date?: str \| null} | BankTransactionLineOut |
| `POST /api/v1/bank/upi-credits/match` | run_meeting |  | `ReferenceIn` {reference: str} | UpiMatchOut |
| `POST /api/v1/bank/upi-requests/{request_id}/answer` | run_meeting or her own |  | `AnswerIn` {said: str} | UpiRequestOut |
| `POST /api/v1/bank/upi-requests` | read_group |  | `UpiRequestIn` {account_id?: str \| null, amount: int, member_id: str, purpose?: str} | UpiLinkOut |
| `PUT /api/v1/bank-accounts/{account_id}/upi` | manage_people |  | `UpiAddressIn` {address?: str \| null} | BankAccountViewOut |

### `routes/books.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/books/check` | see_books |  |  | BooksCheckOut |
| `GET /api/v1/ledger/entries` | see_books | limit? |  | EntryRowOut[] |
| `POST /api/v1/corrections` | run_meeting |  | `CorrectionIn` {entry_id: str, reason: str} | ProposalOut |

### `routes/config.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/config` | signed in |  |  | ConfigOut |
| `GET /api/v1/phrases` | signed in |  |  | {[key]: {[key]: str}} |

### `routes/demo.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `POST /api/v1/demo/reset` | admin (local only) |  | ResetIn \| null | GroupOut \| null |

### `routes/group.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/group/totals` | read_group |  |  | GroupTotalsOut |
| `GET /api/v1/group` | run_meeting |  |  | GroupOut |
| `POST /api/v1/group` | manage_people |  | `GroupIn` {interest_rate_percent_per_month?: int, meeting_frequency?: weekly\|fortnightly\|monthly, name: str, opening_earnings?: int \| null, savings_per_meeting?: int} | GroupOut |

### `routes/health.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/health` | no token (open) |  |  | {[key]: str} |

### `routes/identity.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/consent-notice` | signed in |  |  | NoticeOut |
| `GET /api/v1/devices` | read_group | person_id? |  | DeviceOut[] |
| `GET /api/v1/me` | signed in |  |  | MeOut |
| `GET /api/v1/members/{member_id}/consents` | manage_people or her own |  |  | ConsentsOut |
| `GET /api/v1/recoveries/{recovery_id}` | manage_people |  |  | RecoveryOut |
| `GET /api/v1/roles` | read_group |  |  | RoleOut[] |
| `POST /api/v1/devices/{device_id}/revocations` | read_group |  | `ReasonIn` {reason: str} | ProposalOut |
| `POST /api/v1/devices` | read_group |  | `DeviceIn` {app_version: str, integrity_token?: str \| null, kind?: str, label?: str, person_id: str, public_key: str} | DeviceOut |
| `POST /api/v1/enrolments` | manage_people |  | `EnrolmentIn` {kind?: str, person_id: str} | EnrolmentOut |
| `POST /api/v1/members/{member_id}/aadhaar-check` | manage_people |  | `AadhaarIn` {method: str, token: str} | AadhaarOut |
| `POST /api/v1/members/{member_id}/consents/{purpose}/withdraw` | manage_people |  | `WithdrawIn` {said?: str} | ConsentsOut |
| `POST /api/v1/members/{member_id}/consents` | manage_people |  | `app__identity__schemas__ConsentIn` {language?: str, notice_version: str, purposes: str[], said: str} | ConsentsOut |
| `POST /api/v1/members/{member_id}/pin/check` | run_meeting |  | `PinIn` {pin: str} | PinCheckOut |
| `POST /api/v1/members/{member_id}/voiceprint/check` | run_meeting |  | `VoiceClipIn` {clip: str} | VoiceCheckOut |
| `POST /api/v1/members/{member_id}/voiceprint` | manage_people |  | `VoiceEnrolIn` {clips: str[]} | VoiceprintOut |
| `POST /api/v1/people/{person_id}/roles` | manage_people |  | `RoleIn` {member_id?: str \| null, resolution?: str, role: str} | RoleOut |
| `POST /api/v1/people` | manage_people |  | `PersonIn` {name: str, phone?: str \| null} | {[key]: str} |
| `POST /api/v1/recoveries/{recovery_id}/finish` | manage_people |  | `RecoveryFinishIn` {app_version: str, integrity_token?: str \| null, label?: str, public_key: str} | DeviceOut |
| `POST /api/v1/recoveries` | manage_people |  | `RecoveryIn` {person_id: str, reason: str} | RecoveryOut |
| `POST /api/v1/roles/{role_id}/end` | manage_people |  |  | RoleOut |
| `PUT /api/v1/members/{member_id}/pin` | manage_people |  | `PinIn` {pin: str} | PhraseOut |

### `routes/ledger.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/ledger/accounts` | see_books | on? |  | AccountOut[] |
| `GET /api/v1/ledger/balance-sheet` | see_books | on? |  | BalanceSheetOut |
| `GET /api/v1/ledger/bank-book` | see_books | start?, end? |  | BookOut |
| `GET /api/v1/ledger/cash-book` | see_books | start?, end? |  | BookOut |
| `GET /api/v1/ledger/general-ledger` | see_books | start?, end?, account? |  | AccountLedgerOut[] |
| `GET /api/v1/ledger/income-and-expenditure` | see_books | start?, end? |  | IncomeAndExpenditureOut |
| `GET /api/v1/ledger/loan-ledger` | see_books | start?, end?, member_id? |  | LoanLedgerOut |
| `GET /api/v1/ledger/periods` | see_books |  |  | PeriodOut[] |
| `GET /api/v1/ledger/positions/{member_id}` | see_books or her own | on? |  | PositionOut |
| `GET /api/v1/ledger/rebuild` | admin (local only) |  |  | RebuildOut |
| `GET /api/v1/ledger/receipts-and-payments` | see_books | start?, end? |  | ReceiptsAndPaymentsOut |
| `GET /api/v1/ledger/seals/{seal_id}/proof` | read_group |  |  | ProofOut |
| `GET /api/v1/ledger/trial-balance` | see_books | on? |  | TrialBalanceOut |
| `POST /api/v1/ledger/fingerprints/{day}` | admin (local only) |  |  | FingerprintOut |
| `POST /api/v1/ledger/periods` | run_meeting |  | `app__routes__ledger__PeriodIn` {kind: str, start: str} | PeriodOut |
| `POST /api/v1/ledger/share-out` | run_meeting |  | `ShareOutIn` {meeting_id: str, paid_in?: str, year_start: str} | ProposalOut |
| `POST /api/v1/members/{member_id}/settlement` | run_meeting |  | `SettlementIn` {meeting_id: str} | ProposalOut |

### `routes/loans.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/group-loans/dues` | see_books | day? |  | GroupDuesOut |
| `GET /api/v1/group-loans/subvention` | see_books | start?, end? |  | SubventionOut |
| `GET /api/v1/group-loans/{group_loan_id}/cash-credit` | see_books | day? |  | CashCreditOut |
| `GET /api/v1/group-loans` | see_books |  |  | GroupLoanOut[] |
| `GET /api/v1/loans/credit-plan` | see_books |  |  | CreditPlanOut |
| `GET /api/v1/loans/products` | read_group |  |  | ProductOut[] |
| `GET /api/v1/loans/requests` | see_books | status? |  | LoanRequestOut[] |
| `GET /api/v1/loans/{loan_id}/overdue` | see_books or her own | day? |  | OverdueOut |
| `GET /api/v1/loans/{loan_id}/split` | see_books or her own | amount, day? |  | app__core__shapes__SplitOut |
| `GET /api/v1/loans/{loan_id}` | see_books or her own |  |  | LoanDetailOut |
| `GET /api/v1/loans` | see_books or her own | member_id? |  | LoanOut[] |
| `POST /api/v1/group-loans/{group_loan_id}/answer` | run_meeting |  | `AnswerIn` {said: str} | GroupLoanOut |
| `POST /api/v1/group-loans/{group_loan_id}/repayment` | run_meeting |  | `GroupRepayIn` {amount: int, interest?: int \| null, meeting_id: str, mode?: str, reference?: str} | ProposalOut |
| `POST /api/v1/group-loans` | run_meeting |  | `GroupLoanIn` {account_number?: str, amount: int, credit_limit?: int, disbursed_on: str, drawing_power?: int, effective_on?: str \| null, frequency?: str, fund_source?: str, institution: str, lender_name?: str, loan_type: str, meeting_id: str, method?: str, mode?: str, moratorium_months?: int, period_months: int, rate_bp_per_year: int, reference?: str, renewal_on?: str \| null} | GroupLoanLineOut |
| `POST /api/v1/loans/requests/{request_id}/answer` | run_meeting or her own |  | `AnswerIn` {said: str} | LoanRequestOut |
| `POST /api/v1/loans/requests/{request_id}/appraise` | run_meeting |  |  | AppraisalOut |
| `POST /api/v1/loans/requests/{request_id}/decision` | run_meeting |  | `DecisionIn` {abstain?: int, decision: str, meeting_id: str, no: int, yes: int} | LoanRequestLineOut |
| `POST /api/v1/loans/requests/{request_id}/disbursement` | run_meeting |  | `DisbursementIn` {fund_source?: str, meeting_id: str, paid_from?: str, terms?: TermsIn} | ProposalOut |
| `POST /api/v1/loans/requests` | run_meeting |  | `RequestIn` {amount: int, category?: str, member_id: str, period_months: int, purpose: str, utterance?: str, valid_until?: str \| null} | LoanRequestLineOut |
| `POST /api/v1/loans/schedule-preview` | read_group |  | `PreviewIn` {amount: int, frequency?: str, method?: str, months: int, moratorium_months?: int, rate_bp_per_year?: int \| null, rate_percent_per_month?: int \| null, starts_on: str} | SchedulePreviewOut |
| `POST /api/v1/loans/{loan_id}/close` | run_meeting |  |  | LoanOut |
| `POST /api/v1/loans/{loan_id}/reschedule` | run_meeting |  | `RescheduleIn` {frequency?: str \| null, meeting_id?: str \| null, method?: str \| null, months: int, moratorium_months?: int, reason: str} | ProposalOut |
| `POST /api/v1/loans/{loan_id}/write-off` | run_meeting |  | `WriteOffIn` {meeting_id: str, resolution: str} | ProposalOut |

### `routes/lokos.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/lokos/cutoff.xlsx` | manage_people | on? |  | file: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet |
| `GET /api/v1/lokos/meetings/{meeting_id}.xlsx` | manage_people |  |  | file: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet |
| `GET /api/v1/lokos/profiles.xlsx` | manage_people |  |  | file: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet |

### `routes/meetings.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/meetings/plan` | read_group | start, end |  | PlannedOut[] |
| `GET /api/v1/meetings/{meeting_id}/agenda` | run_meeting |  |  | AgendaOut |
| `GET /api/v1/meetings/{meeting_id}/attendance` | read_group |  |  | MarkOut[] |
| `GET /api/v1/meetings/{meeting_id}/dues/{member_id}` | run_meeting or her own |  |  | DuesOut |
| `GET /api/v1/meetings/{meeting_id}/export.csv` | run_meeting |  |  | file: text/csv |
| `GET /api/v1/meetings/{meeting_id}/group-transactions` | read_group |  |  | GroupTransactionOut[] |
| `GET /api/v1/meetings/{meeting_id}/summary` | run_meeting |  |  | SummaryOut |
| `GET /api/v1/meetings/{meeting_id}/totals` | read_group |  |  | MeetingTotalsOut |
| `GET /api/v1/meetings/{meeting_id}` | read_group |  |  | MeetingOut |
| `GET /api/v1/meetings` | read_group |  |  | MeetingListItem[] |
| `GET /api/v1/practice-meetings/{practice_id}` | read_group |  |  | PracticeOut |
| `POST /api/v1/group-transactions/{row_id}/confirm` | run_meeting |  | `SaidIn` {said: str} | GroupTransactionOut |
| `POST /api/v1/meetings/{meeting_id}/attendance/marks` | run_meeting |  | `MarksIn` {marks: MarkIn[]} | MarkOut[] |
| `POST /api/v1/meetings/{meeting_id}/cash-count` | run_meeting |  | `CashCountIn` {counted?: int \| null, notes?: {[key]: int} \| null, reason?: str} | CashCountOut |
| `POST /api/v1/meetings/{meeting_id}/close` | run_meeting |  |  | CloseOut |
| `POST /api/v1/meetings/{meeting_id}/group-transactions` | run_meeting |  | `GroupTransactionIn` {amount: int, institution?: \|VO\|CLF\|SRLM\|Bank\|Others, interest?: int, kind: bank_deposit\|bank_withdrawal\|vo_repayment\|expense\|grant\|other_receipt, mode?: cash\|bank\|online, purpose?: str, reference?: str} | GroupTransactionOut |
| `POST /api/v1/meetings/{meeting_id}/open-with-reason` | run_meeting |  | `OpenWithReasonIn` {reason: str} | MeetingOut |
| `POST /api/v1/meetings/{meeting_id}/seal` | run_meeting |  |  | ProposalOut |
| `POST /api/v1/meetings/{meeting_id}/withdrawals` | run_meeting |  | `WithdrawalIn` {amount: int, member_id: str, savings_type?: str} | ProposalOut |
| `POST /api/v1/meetings` | run_meeting |  | MeetingCreate \| null | MeetingOut |
| `POST /api/v1/practice-meetings/{practice_id}/confirm` | read_group |  | `SaidIn` {said: str} | PracticeOut |
| `POST /api/v1/practice-meetings/{practice_id}/end` | read_group |  |  | PracticeOut |
| `POST /api/v1/practice-meetings/{practice_id}/turns` | read_group |  | `PracticeTurnIn` {alternatives?: AlternativeIn[], confidence?: number \| null, fine?: int, member_id: str, repayment?: int, savings?: int, source?: browser\|server\|sarvam\|wispr\|keypad\|vosk, transcript?: str \| null} | PracticeOut |
| `POST /api/v1/practice-meetings` | read_group |  |  | PracticeOut |
| `PUT /api/v1/meetings/{meeting_id}/attendance` | run_meeting |  | `AttendanceIn` {present_member_ids: str[]} | AttendanceSetOut |

### `routes/members.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `DELETE /api/v1/members/{member_id}` | manage_people |  |  | OkOut |
| `GET /api/v1/members/{member_id}/balance` | see_books or her own | kind? |  | BalanceOut |
| `POST /api/v1/members` | manage_people |  | `MemberIn` {aliases?: str[], consent?: ConsentAnswer \| null, loan_principal?: int, name_devanagari?: str, name_roman: str, savings_total?: int} | MemberOut |

### `routes/notes.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/meetings/{meeting_id}/notes/export` | read_group | format? |  | file: application/json, text/markdown |
| `GET /api/v1/meetings/{meeting_id}/notes/readback` | read_group |  |  | NotesReadbackOut |
| `GET /api/v1/meetings/{meeting_id}/notes` | read_group |  |  | NotesOut |
| `POST /api/v1/meetings/{meeting_id}/notes/approve` | run_meeting |  |  | NotesOut |
| `POST /api/v1/meetings/{meeting_id}/notes/draft` | run_meeting |  | DraftIn \| null | NotesOut |
| `POST /api/v1/meetings/{meeting_id}/notes/items/{item_id}/correct` | run_meeting |  | `NoteCorrectIn` {action: remove\|replace, text_hi?: str} | NoteCorrectedOut |
| `POST /api/v1/meetings/{meeting_id}/notes/sections/{key}/approve` | run_meeting |  |  | NotesOut |

### `routes/people.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/office-bearers` | read_group |  |  | OfficeBearersOut |
| `POST /api/v1/people/{person_id}/passkeys/options` | manage_people |  |  | object |
| `POST /api/v1/people/{person_id}/passkeys` | manage_people |  | `PasskeyIn` {credential: object, device_label?: str} | PhraseOut |
| `PUT /api/v1/office-bearers` | manage_people |  | `OfficeBearersIn` {president: str, resolution?: str, secretary: str, treasurer: str} | OfficeBearersOut |

### `routes/proposals.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/money` | read_group |  |  | MoneyStatusOut |
| `GET /api/v1/proposals/mine` | read_group |  |  | InvolvedOut[] |
| `GET /api/v1/proposals/{proposal_id}/status` | see_books or her own |  |  | StatusOut |
| `GET /api/v1/proposals/{proposal_id}/why` | see_books or her own |  |  | PhraseOut |
| `GET /api/v1/proposals/{proposal_id}` | see_books or her own |  |  | ProposalOut |
| `GET /api/v1/proposals` | see_books | meeting_id? |  | ProposalOut[] |
| `POST /api/v1/money/pause` | run_meeting |  | `PauseIn` {reason?: str} | ProposalOut |
| `POST /api/v1/money/resume` | run_meeting |  |  | ProposalOut |
| `POST /api/v1/office-bearers/proposals` | manage_people |  | `OfficeBearersIn` {president: str, resolution?: str, secretary: str, treasurer: str} | ProposalOut |
| `POST /api/v1/proposals/{proposal_id}/cancel` | run_meeting |  |  | ProposalOut |
| `POST /api/v1/proposals/{proposal_id}/consent` | run_meeting or her own |  | `app__approvals__schemas__ConsentIn` {said: str} | ProposalOut |
| `POST /api/v1/proposals/{proposal_id}/execute` | run_meeting |  |  | ProposalOut |
| `POST /api/v1/proposals/{proposal_id}/signatures/options` | read_group |  | `SignatureOptionsIn` {person_id: str} | object |
| `POST /api/v1/proposals/{proposal_id}/signatures` | read_group |  | `SignatureIn` {credential: object, decision?: approve\|reject, reason?: str} | ProposalOut |

### `routes/registry.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/cutoff-sheets/{sheet_id}` | manage_people |  |  | CutoffOut |
| `GET /api/v1/directory` | read_group |  |  | DirectoryOut |
| `GET /api/v1/groups/{group_id}/bank-accounts` | see_books or her own | member_id? |  | BankAccountOut[] |
| `GET /api/v1/groups/{group_id}/bylaws/on` | read_group | day |  | BylawsOut |
| `GET /api/v1/groups/{group_id}/bylaws` | read_group |  |  | BylawsOut[] |
| `GET /api/v1/groups/{group_id}/versions` | read_group |  |  | VersionOut[] |
| `GET /api/v1/groups/{group_id}` | read_group |  |  | ProfileOut |
| `GET /api/v1/locations` | signed in | q?, codes?, level?, parent?, limit? |  | PlaceOut[] |
| `GET /api/v1/members/{member_id}/profile` | manage_people or her own |  |  | MemberProfileOut |
| `PATCH /api/v1/groups/{group_id}` | manage_people |  | `GroupUpdateIn` {address?: str \| null, formation_date?: str \| null, lgd_code?: str \| null, name?: str \| null, promoted_by?: str \| null, reason?: str, shg_type?: str \| null, special_tags?: str[] \| null, status?: str \| null, system_tag?: str \| null} | ProfileOut |
| `PATCH /api/v1/members/{member_id}/profile` | manage_people |  | `MemberProfileIn` {age_years?: int \| null, cadre_category?: str \| null, cadre_role?: str \| null, date_of_birth?: str \| null, gender?: str \| null, insurance_type?: str \| null, insurance_valid_until?: str \| null, joined_on?: str \| null, kyc_document_type?: str \| null, kyc_id_number?: str \| null, kyc_id_type?: str \| null, language?: str \| null, name_devanagari?: str \| null, name_roman?: str \| null, nominee_name?: str \| null, nominee_relation?: str \| null, phones?: str[] \| null, photo_key?: str \| null, relation_name?: str \| null, relation_type?: str \| null} | MemberProfileOut |
| `POST /api/v1/bank-accounts/{account_id}/primary` | manage_people |  |  | BankAccountOut |
| `POST /api/v1/cutoff-sheets/{sheet_id}/cancel` | manage_people |  |  | PhraseOut |
| `POST /api/v1/cutoff-sheets/{sheet_id}/rows/{row}/confirm` | manage_people |  | `SaidIn` {said: str} | CutoffOut |
| `POST /api/v1/cutoff-sheets/{sheet_id}/submit` | manage_people |  |  | ProposalOut |
| `POST /api/v1/cutoff-sheets` | manage_people |  | `CutoffIn` {cutoff_date: str, earnings?: int, rows: object[]} | CutoffOut |
| `POST /api/v1/groups/{group_id}/bank-accounts` | manage_people |  | `BankAccountIn` {bank_name: str, branch: str, ifsc: str, member_id?: str \| null, number: str, opened_on?: str \| null, passbook_checked?: bool} | BankAccountOut |
| `POST /api/v1/groups/{group_id}/bylaws` | manage_people |  | `BylawsIn` {effective_from: str, resolution: str, rules: object} | BylawsOut |
| `POST /api/v1/groups/{group_id}/lokos-code` | manage_people |  | `LokosCodeIn` {code: str, on: str} | ProfileOut |
| `POST /api/v1/groups/{group_id}/parent` | manage_people |  | `ParentIn` {parent_id: str} | ProfileOut |
| `POST /api/v1/groups/{group_id}/rejection` | manage_people |  | `NoteIn` {note: str} | ProfileOut |
| `POST /api/v1/groups/{group_id}/submit` | manage_people |  |  | ProfileOut |
| `POST /api/v1/groups` | signed in |  | `GroupCreateIn` {address?: str \| null, formation_date?: str \| null, kind?: str, lgd_code?: str \| null, name: str, promoted_by?: str \| null, shg_type?: str \| null, special_tags?: str[] \| null, status?: str \| null, system_tag?: str \| null} | ProfileOut |
| `POST /api/v1/members/{member_id}/lokos-code` | manage_people |  | `LokosCodeIn` {code: str, on: str} | MemberProfileOut |
| `POST /api/v1/members/{member_id}/name-variants` | manage_people |  | `VariantIn` {text: str} | MemberProfileOut |
| `POST /api/v1/members/{member_id}/status` | manage_people |  | `MemberStatusIn` {on?: str \| null, reason?: str, status: str} | MemberProfileOut |

### `routes/sign_in.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `POST /api/v1/enrolments/redeem` | no token (open) |  | `RedeemIn` {app_version: str, code: str, integrity_token?: str \| null, kind?: str, public_key: str} | DeviceOut |
| `POST /api/v1/sessions/challenge` | no token (open) |  | `DeviceChallengeIn` {device_id: str} | DeviceChallengeOut |
| `POST /api/v1/sessions/end` | no token (open) |  |  | nothing (204) |
| `POST /api/v1/sessions/refresh` | no token (open) |  | `RefreshIn` {challenge: str, refresh_token: str, signature: str} | TokensOut |
| `POST /api/v1/sessions` | no token (open) |  | `SessionIn` {challenge: str, device_id: str, signature: str} | TokensOut |

### `routes/speech.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/voice/languages` | signed in |  |  | LanguageOut[] |
| `POST /api/v1/meetings/{meeting_id}/dictate` | run_meeting |  | multipart: audio?: str \| null, language?: str, member_id?: str \| null | DictateOut |
| `POST /api/v1/stt` | read_group |  | multipart: audio?: str \| null, expect?: str, language?: str | HeardOut |
| `POST /api/v1/tts` | read_group |  | `TtsIn` {language?: str, pace?: number, phrase_key?: str \| null, text?: str, voice?: str \| null} | SpokenOut |

### `routes/sync.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/sync/changes` | read_group | cursor?, limit? |  | ChangesOut |
| `GET /api/v1/sync/snapshot` | run_meeting |  |  | SnapshotOut |
| `POST /api/v1/sync/events` | read_group |  | `EventsIn` {device_id: str, events: Envelope[]} | EventsOut |

### `routes/transactions.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/rechecks` | see_books |  |  | RecheckOut[] |
| `GET /api/v1/turns/{turn_id}` | run_meeting |  |  | TurnOut |
| `POST /api/v1/meetings/{meeting_id}/turns` | run_meeting |  | `TurnIn` {member_id: str, paid_by_member_id?: str \| null} | TurnOut |
| `POST /api/v1/transactions/{transaction_id}/confirm` (deprecated) | run_meeting |  |  | ConfirmOut |
| `POST /api/v1/transactions/{transaction_id}/correct` (deprecated) | run_meeting |  | `CorrectIn` {amount: int, field: savings\|repayment\|fine} | TransactionOut |
| `POST /api/v1/transactions` (deprecated) | run_meeting |  | `TransactionCreate` {alternatives?: AlternativeIn[], confidence?: number \| null, fine?: int, meeting_id: str, member_id: str, repayment?: int, savings?: int, source?: browser\|server\|sarvam\|wispr\|keypad\|vosk, transcript?: str \| null} | TransactionOut |
| `POST /api/v1/turns/{turn_id}/confirm` | run_meeting |  | `ConfirmTurnIn` {said?: str \| null} | ConfirmOut |
| `POST /api/v1/turns/{turn_id}/correct` | run_meeting |  | `CorrectTurnIn` {amount: int, field: savings\|repayment\|fine, reason?: str} | CorrectTurnOut |
| `POST /api/v1/turns/{turn_id}/recheck/clear` | run_meeting |  | `RecheckClearIn` {note: str} | RecheckOut |
| `POST /api/v1/turns/{turn_id}/record` | run_meeting |  | `RecordIn` {alternatives?: AlternativeIn[], confidence?: number \| null, fine?: int, repayment?: int, savings?: int, source?: browser\|server\|sarvam\|wispr\|keypad\|vosk, transcript?: str \| null} | TransactionOut |

### `routes/understand.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `POST /api/v1/understand` | run_meeting |  | `UnderstandIn` {alternatives?: AlternativeIn[], confidence?: number \| null, expect: amounts\|yes_no\|field\|one_amount\|cash_count\|balance_question\|notes_action\|intent\|member, meeting_id: str, member_id?: str \| null, source?: browser\|server\|sarvam\|wispr\|keypad\|vosk, transcript?: str, waiting_for?: confirm\|turn \| null} | UnderstandOut |

### `routes/utterances.py`

| Method and path | Who | Query | Body | Returns |
| --- | --- | --- | --- | --- |
| `GET /api/v1/meetings/{meeting_id}/utterances` | run_meeting |  |  | UtteranceOut[] |
| `POST /api/v1/meetings/{meeting_id}/utterances` | run_meeting |  | `UtteranceIn` {alternatives?: AlternativeIn[], confidence?: number \| null, kind?: payment_turn\|discussion\|closing_question, member_id?: str \| null, source?: browser\|server\|sarvam\|wispr\|keypad\|vosk, text: str} | UtteranceOut |

---

## Appendix B: sync events [server: built in S2, app: built in A2]

Each event's `apply_event` calls the service function named, which is the same one the online
route calls, after the online route's own access rule. Ids in a body (`meeting_id`, `turn_id`,
`row_id`, `request_id`, `utterance_id`) are ULIDs made on the phone; the server keeps them
(section 4, S2). A proposal an event makes (`withdrawal.requested`, `loan.disbursement_requested`)
takes the event's own id. The group and meeting come from the envelope: an event that writes in a
meeting must carry its `meeting_id`. Money fields are whole-rupee integers, and `confidence` is
an integer in thousandths (0 to 1000), since signed JSON carries no floats. A body with a field
not listed here is refused (`sync_bad_body`). `backend/app/sync/events.py` holds each body.

| Type | Body | Online twin | Service function |
| --- | --- | --- | --- |
| `meeting.started` | `{meeting_id, date}` | `POST /meetings` | `meetings.lifecycle` start, plus the `meeting_open` proposal |
| `meeting.opened_with_reason` | `{reason}` | `POST /meetings/{id}/open-with-reason` | `meetings.lifecycle` open with two |
| `attendance.marked` | `{marks: [{member_id, present, late, reason}]}` | `POST /meetings/{id}/attendance/marks` | `meetings.attendance.mark_attendance` |
| `turn.started` | `{turn_id, member_id, paid_by_member_id?}` | `POST /meetings/{id}/turns` | `meetings.turns` start |
| `turn.recorded` | `{turn_id, savings, repayment, fine, transcript?, alternatives: [{text, confidence}], confidence?, source}` | `POST /turns/{id}/record` | `meetings.turns.record_turn`, then `meetings.referee.referee_turn` (the server parser as referee; the result carries `recheck`) |
| `turn.confirmed` | `{turn_id, said}` | `POST /turns/{id}/confirm` | `meetings.turns` confirm |
| `turn.corrected` | `{turn_id, field, amount, reason}` | `POST /turns/{id}/correct` | `meetings.turns.correct_turn` |
| `group_transaction.added` | `{row_id, kind, amount, interest, mode, institution, reference, purpose}` | `POST /meetings/{id}/group-transactions` | `meetings.group_transactions.add_group_transaction` |
| `group_transaction.answered` | `{row_id, said}` | `POST /group-transactions/{id}/confirm` | `confirm_group_transaction` |
| `bank_transaction.recorded` | `{row_id, account_id, kind, amount, value_date, mode, reference, cheque_no, to_account_id}` | `POST /bank/transactions` | `bank.transactions.record_bank_transaction` |
| `bank_transaction.answered` | `{row_id, said}` | `POST /bank/transactions/{id}/answer` | `confirm_bank_transaction` |
| `loan_request.made` | `{request_id, member_id, amount, purpose, period_months, category, valid_until, utterance}` | `POST /loans/requests` | `loans.requests.request_loan` |
| `loan_request.answered` | `{request_id, said}` | `POST /loans/requests/{id}/answer` | `confirm_request` |
| `loan_request.decided` | `{request_id, decision, yes, no, abstain}` (in a meeting) | `POST /loans/requests/{id}/decision` | `record_group_decision` |
| `loan.disbursement_requested` | `{request_id, fund_source, paid_from}` (in a meeting) | `POST /loans/requests/{id}/disbursement` | `loans.disburse.propose_disbursement` |
| `withdrawal.requested` | `{member_id, amount, savings_type}` | `POST /meetings/{id}/withdrawals` (S5, built) | `approvals` `withdrawal` proposal |
| `proposal.consented` | `{subject_event_id \| proposal_id, said}` | `POST /proposals/{id}/consent` | `approvals.proposals` consent |
| `cash.counted` | `{counted, notes, reason}` | `POST /meetings/{id}/cash-count` | `meetings.cash_check` |
| `meeting.closed` | `{}` | `POST /meetings/{id}/close` | `meetings.lifecycle` close |
| `meeting.seal_requested` | `{}` | `POST /meetings/{id}/seal` | `meetings.seal.seal_meeting` |
| `signature.offline` | `{subject_event_id, person_id, decision, reason, nonce, issued_at, credential}` | `POST /proposals/{id}/signatures` | `approvals.add_offline_signature` (S3) |
| `utterance.recorded` | `{utterance_id, kind, text, member_id?, alternatives, confidence?, source}` | `POST /meetings/{id}/utterances` | `add_utterance` |

**Refusals come back as data, not as HTTP errors.**

```json
{"id": "01JF...", "status": "refused", "code": "not_present", "speak": "...", "show": "..."}
```

The batch itself returns 200 unless the whole request is malformed or unsigned.

---

## Appendix C: proposal kinds and who signs

This is from `backend/app/approvals/policy.py` (`RULES_VERSION` 2026-12-09.7). "Signatures" is
the default count; a group's bylaws can raise the loan count (`large_loan_from`). "Her consent"
means the member it is for must say "haan" herself (`POST /proposals/{id}/consent`) before the
office bearers sign. Every kind that moves money needs an open meeting.

| Kind | Signatures | Her consent | Created by |
| --- | --- | --- | --- |
| `meeting_open` | 3 (2 with a spoken reason) | | `POST /meetings` |
| `meeting_seal` | 3 | | `POST /meetings/{id}/seal` |
| `loan` | 2 (3 at `large_loan_from`) | yes | `POST /loans/requests/{id}/disbursement`, or Ask Sakhi |
| `withdrawal` | 2 | yes | `POST /meetings/{id}/withdrawals` (S5), or Ask Sakhi |
| `deposit` | 1 | yes | Ask Sakhi |
| `correction` | 2 | | `POST /turns/{id}/correct` after "haan", or `POST /corrections` |
| `group_payment` | 2 | | `POST /group-transactions/{id}/confirm` for money out |
| `bank_withdrawal`, `bank_transfer` | 2 | | `POST /bank/transactions/{id}/answer` |
| `group_loan_repayment` | 2 | | `POST /group-loans/{id}/repayment` |
| `loan_reschedule` | 2 | yes | `POST /loans/{id}/reschedule` |
| `loan_write_off` | 3, with a resolution | | `POST /loans/{id}/write-off` |
| `share_out` | 3 | | `POST /ledger/share-out` |
| `settlement` | 2 | | `POST /members/{id}/settlement` |
| `office_bearers` | 2, with a resolution | | `POST /office-bearers/proposals` |
| `pause_money` / `resume_money` | 1 / 2 | | `POST /money/pause`, `/money/resume` |
| `revoke_device`, `recovery` | 3 (two office bearers and the CRP) | | `POST /devices/{id}/revocations`, `POST /recoveries` |
| `cutoff` | 3 (the CRP and two office bearers) | | `POST /cutoff-sheets/{id}/submit` |
