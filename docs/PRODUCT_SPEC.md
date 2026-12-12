# Lekha Sakhi: full product specification and function map

Dec 7, 2026 · @pratham

## Summary

Lekha Sakhi becomes one product with four ways in: an Android app that runs the meeting on the group phone, the same app on each woman's own phone, a web console for bookkeepers and federations, and a voice line for basic phones. Behind them, one server keeps tamper-evident books shaped like LokOS, so sending data to the government system is a mapping, not a rebuild.

Six rules shape every function in this document:

- **Voice first.** Every action can be spoken and every number is read back in her language before it counts.
- **The AI proposes, the women decide.** No AI output moves money; fixed rules check it and office bearers approve it.
- **No single person moves money.** Loans, withdrawals and corrections need a quorum of office bearers, signed on their own phones.
- **Offline first.** A meeting runs fully without internet and syncs later without double entries.
- **LokOS-shaped from day one.** Profiles, meetings and transactions use LokOS's structure and names, plus a few fields of our own.
- **Private by default.** Her balance is spoken only to her, no Aadhaar numbers are stored, and data stays in India.

&#91;embedded content: product map · 4 ways in, 20 server modules, 8 outside systems\]

All four ways in reach the same server, where nineteen feature modules sit on one core; the money and trust group is the part no AI output can bypass.

The function map sections are written to be handed to coding agents one module at a time, in the order given in "Build order" at the end. Nothing here is code; each function is described by its job, inputs, outputs and rules.

## Who uses it

Eight roles use Lekha Sakhi, and only office bearers acting together can approve money. Every role check runs on the server, never only in the app.

| Role | Uses | Can do | Never does |
| --- | --- | --- | --- |
| Member (didi) | The group phone in meetings; her own phone, a basic phone through missed call and IVR, or WhatsApp | Speak her payments; hear her balance and loan; ask for a loan or withdrawal; set goals; join schemes through a hand-off; raise a dispute; give or withdraw consent | Approve money for others; hear other members' balances outside the meeting |
| Office bearer: president, secretary, treasurer | Her own smartphone with a passkey; the group's fingerprint scanner if she has no smartphone | Everything a member does; open and seal meetings; approve proposals; the treasurer also handles cash and bank slips | Approve her own request; approve alone |
| SHG bookkeeper | The group phone; the console on a tablet or laptop | Run the meeting; record group transactions; scan passbooks; prepare reports and LokOS exports | Approve money; change a sealed record |
| Community resource person, including Bank Sakhi and BC Sakhi | Own phone and the console | Support several groups; verify opening balances; approve a lost-phone recovery; take hand-offs for bank linkage, insurance and pension | See groups not assigned to her; move money |
| Federation: VO and CLF office bearers and bookkeepers | Console | Receive meeting seals; lend CIF; see group health and alerts; handle escalated disputes | Change an SHG's books |
| Block and state staff: BPM, SRLM and partner NGO admins | Console | Approve group profiles as LokOS does; see dashboards; manage message templates, rates and language packs | See a member's money except during a logged investigation |
| Bank branch or BC point | A read-only link the group chooses to share | Read the bank linkage pack and shared statements | Anything else |
| Lekha Sakhi support and engineers | Admin tools | Fix technical problems | Read member data without two-person, time-limited, logged access |

## Feature catalogue

The product has nineteen feature modules on a shared core. Each feature below earns its place by saving the women time, protecting their money, or getting them credit and cover they qualify for.

| Module | Features | Main users |
| --- | --- | --- |
| Identity and access | Passkey sign-in with her own fingerprint; office-bearer quorum for meetings and money; device binding; lost-phone recovery by two office bearers and a CRP; PIN for the voice line; optional voice match; consent recorded by voice; roles granted by group resolution; Aadhaar face or fingerprint later through a partner | Everyone |
| Group and member registry | LokOS-shaped SHG, VO and CLF profiles; members with KYC status, bank accounts, insurance, cadre roles and nominee; office bearers and signatories; versioned bylaws for savings, meeting day, interest, fines, loan limits, approval amounts, rounding and share-out; LGD location codes; import of a LokOS-style cut-off sheet; profile approval states as in LokOS | Bookkeeper, CRP, block staff |
| Meetings | Schedule from the bylaws; opening quorum; attendance with reasons; agenda with each member's dues; voice turns for savings, repayments, fines and other receipts; payments sent through another member; group transactions; cash count with a note counter; close and seal; practice meetings | Group phone |
| Voice | On-device listening and speaking; cloud listening as backup; Hindi first, then more languages; number words for each language; names across scripts; intent detection; an LLM only for messy sentences; read-back in words; keypad fallback; noise handling | Everyone |
| Ledger | Double-entry books; savings by type for each member; cash book, bank book, loan ledger, general ledger; trial balance, receipts and payments, income and expenditure, balance sheet; hash chain and seals; corrections by reversal; period close; year-end share-out | Bookkeeper, federation |
| Loans | Internal loans from the group fund; CIF loans from the VO; bank term loans and cash credit; voice requests; appraisal with reasons; group decision; schedules with moratorium; repayment split; overdue tracking; rescheduling; Micro Credit Plan | Members, office bearers |
| Approvals | A proposal for every money or rule change; quorum by amount; signatures bound to the exact proposal; expiry; a pause button; spoken reasons | Office bearers |
| Bank | SHG bank accounts; deposits, withdrawals, transfers, charges and interest; passbook photo scan; statement upload; bank reconciliation; UPI payments into the SHG account, matched to members | Treasurer, bookkeeper |
| Planner | Group loan planner; personal goals; scheme matching with costs and deadlines; premium reminders; insurance and pension tracking; SIP explanation with hand-off | Members |
| Livelihoods | Her income activities; a monthly income diary by voice; Lakhpati progress; inputs for loan plans | Members, CRP |
| Meeting notes | Draft from Gemini or a template; checker; read-back; approval; signed with the meeting seal | Group phone |
| Ask Sakhi | Questions on balances, dues, notes, schemes and goals; "kyun?" explanations; requests become proposals, never actions | Everyone |
| Reports | Member passbook as PDF and audio; voice receipts; Panchasutra grading; bank linkage pack; monthly statements; audit pack; LokOS exports | Bookkeeper, federation, bank |
| Federation | VO and CLF dashboards; seal inbox with chain checks; CIF lending and repayment; alerts; escalated disputes | VO, CLF |
| Notifications | WhatsApp voice notes; DLT-registered SMS without amounts; IVR calls and missed-call balance; push; quiet hours; language choice | Everyone |
| Sync | Offline event log; signed batches; one writer per meeting; safe retries; conflicts shown to people | Group phone |
| Integrations | LokOS export and API adapter; bank statements through an Account Aggregator partner; Aadhaar partner; myScheme links; speech and LLM providers; Wispr Flow dictation | System |
| Trust | "Hisaab jaanchiye" check; daily fingerprint to the federation; odd-pattern alerts; disputes; data rights requests; audit log | Everyone |
| Help | Practice meeting with demo data; voice help; short audio lessons; what's new | Everyone |

**Left out on purpose:** crypto wallets, a lending marketplace, ads, a social feed, points or badges that reward borrowing, AI picks of specific funds, and any payment the app starts by itself.

## Workflows for the women

These workflows cover a group's whole life. Each one ends with something she can hear: a read-back, a receipt or a reason.

### Forming a group, or bringing in an existing one

1. A CRP or bookkeeper creates the SHG profile: name, formation date, promoter, address with LGD codes, bank account, meeting frequency and day, savings amounts and interest rates.
2. Members are added at a meeting; each gives spoken consent before anything about her is saved.
3. The group chooses its office bearers by a spoken resolution, and each registers a passkey on her own phone.
4. A group with paper books fills a cut-off sheet: each member's savings by type and every running loan with its date, amount, rate, instalments, purpose, amount repaid, outstanding and overdue. The CRP verifies it and the office bearers seal it as the opening "cut-off meeting", the same idea LokOS uses.
5. The profile is marked ready for LokOS. Once the block approves it there, the LokOS codes are stored against the group and each member.

### A meeting day

&#91;embedded content: meeting day · 4 lanes, from opening quorum to seal and sync\]

Each turn loops through hear, speak, read back and "haan" before the next member starts. Opening, money proposals and the seal each need office bearers' fingerprints on their own phones, and the server checks everything again when the phone syncs.

Requests raised in a meeting are decided in that meeting or a later one, never in between. Between meetings nothing moves group money.

### A loan from request to closure

&#91;embedded content: loan lifecycle · 12 states, one step that moves money\]

1. **Requested** by voice in a meeting, with the amount, purpose, period and validity date that LokOS records.
2. **Appraised** by fixed rules that give spoken reasons: savings, attendance, overdue loans, money available and, with her consent, her income.
3. **Decided** by the group's tally. A no is read aloud with its reason; a request not decided by its validity date lapses.
4. **Signed** by the office-bearer quorum, after which the money is paid and the schedule starts.
5. **Repaid** interest first. A missed date makes the loan overdue, and the group can approve new terms to reschedule it.
6. **Closed** when fully repaid, or written off only with all three office bearers and a group resolution.

### Her savings goal and schemes

1. She says the goal: "Beti ki padhai ke liye paanch saal mein pachaas hazaar."
2. She hears the monthly amount, where to keep it, and the schemes she qualifies for, with their cost and deadline.
3. She says "haan" and the goal becomes a voluntary saving line with its own progress.
4. For a scheme, the app hands her to the Bank Sakhi or BC Sakhi with a spoken checklist of documents, and tracks the status until the policy or account is active.
5. Before each premium or deposit date she gets a reminder in her language.

### Leaving the group

1. She, or the group after a death, tells the meeting she is leaving.
2. The app works out the settlement: her savings of every type, plus her share of the surplus, minus any loan and dues.
3. Office bearers approve the settlement; the cash or bank payment is recorded, to the nominee if she has died.
4. Her profile becomes inactive. Her personal details are reduced to the minimum once the legal retention period ends.

### The year-end share-out

1. At the period close, the ledger works out the surplus: interest, fines and other income, minus expenses.
2. The bylaws say how it is shared: in proportion to savings, or equally.
3. The app proposes each member's share; office bearers approve; it is paid out or added to her savings, recorded as LokOS's "Dividend Payment".

### When something looks wrong

1. Any member says "mera hisaab galat hai" or taps the complaint button.
2. A case opens with the entries she points to, and the office bearers hear it at the next meeting.
3. A real mistake is fixed by a correction proposal that reverses the entry and needs quorum; she hears her corrected balance.
4. A case still open after two meetings goes to the CRP, then to the VO.
5. Anyone can press "Hisaab jaanchiye" at any time. If the chain is broken, the federation is alerted at once.

### Between meetings

- **Her balance:** a missed call, the IVR line with her PIN, a WhatsApp voice note, or the app on her phone.
- **Reminders:** meeting day, her instalment, a premium date or her goal.
- **For office bearers:** alerts about pending requests, an unverified meeting or a broken seal.

## End-to-end pipeline

A spoken amount travels through seven stages: the phone hears it, understands it, reads it back, and records it as a signed offline event; the server re-checks and posts it; jobs then pass the sealed result to her receipt, the federation and LokOS. The server is the referee for everything the phone does.

&#91;embedded content: architecture · phones, server, stores and outside systems\]

Phones talk only to the API. The modules re-check every event before the ledger posts it, the worker handles everything that can wait until after the seal, and the keys live apart from the data they protect.

### The path of one payment

1. **Hear, on the phone.** Voice activity detection trims silence; sherpa-onnx transcribes on the phone. If confidence is low and there is signal, the clip goes to the server's IndicConformer or Sarvam. The keypad is the last resort.
2. **Understand, on the phone.** The rule parser for numbers, names and fields runs on the phone. It is a TypeScript port of today's Python `language/` package, and both must pass the same fixture corpus.
3. **Confirm.** The phone reads the amounts back in words; her "haan" makes them count.
4. **Record offline.** The phone appends an event to its encrypted local log with a client id, a per-device sequence number, the previous event's hash and the device's signature.
5. **Sync.** When online, the outbox sends signed batches. The server checks signatures and sequence, re-runs the Python parser and the money rules as referee, and applies each event once.
6. **Post.** The ledger writes double entries, extends the hash chain and updates her position.
7. **After the seal.** Jobs send voice receipts, the federation copy, the daily fingerprint, the LokOS export and the reports.

### Where each step runs

| Step | On the phone | On the server | Works without internet |
| --- | --- | --- | --- |
| Listening | sherpa-onnx model for her language | IndicConformer, Sarvam or Bhashini | Yes |
| Parsing | TypeScript rule parser | Python parser as referee | Yes |
| LLM help for messy sentences | None | Gemini or Sarvam through the adapter | No; the app asks again or opens the keypad |
| Read-back | On-device voice or cached audio | Indic Parler-TTS makes the cached prompts | Yes |
| Office-bearer approval | Passkey on each office bearer's own phone, passed by QR when offline | Signature verified before any money posts | Yes, verified on sync |
| Ledger | Provisional balances | The only authoritative postings | Provisional only |
| Receipts | Spoken on the spot | WhatsApp voice note after sync; an SMS only says it is ready | Partly |

**Offline approvals by QR.** When there is no signal, the group phone shows a QR holding the proposal's hash and a fresh challenge. Each office bearer scans it, touches her fingerprint, and her phone shows a QR with the signed answer for the group phone to scan. The server verifies every signature on sync; until then the money shows as "approved, waiting for check".

### Sync rules

- **One writer per meeting.** Only the phone that opened a meeting records its entries; other phones only sign.
- **Events never change.** A correction is a new event that reverses an old one.
- **The server decides.** It re-validates every event; a rejected event returns with a reason and appears on the group phone as "needs attention" for office bearers.
- **Profile edits carry a version.** Two conflicting edits to a name or phone number ask a person to choose.
- **Retries are safe.** The event id makes a repeated batch harmless.
- **Time.** Each event keeps device time, but server receipt order decides across devices; a meeting's date is fixed when it opens.

### Targets to test

These are design targets, not measurements: read-back starts within 1.5 seconds of her finishing on an entry-level Android phone; a 20-member meeting's money turns take under 30 minutes; a full sync of one meeting takes under 10 seconds on a 2G-quality connection.

## LokOS-ready data model

Every table mirrors a LokOS screen: profiles, a meeting with attendance, member transactions, group transactions, bank and cash, corrections and the loan ledger. LokOS's data dictionary and API are not public, so the names here come from its public user manuals; the integration then becomes a field map, not a redesign.

### What is public about LokOS

- Digital India Corporation built and runs LokOS for NRLM on web and mobile, with 30+ related apps serving over 10 crore SHG members and 98 lakh community organisations ([Digital India Corporation](https://dic.gov.in/projects/lokos-lok-people-os-operating-system/)).
- A meeting is either Regular or Cut-off, and its menu has four parts: Attendance, Member Transaction, Group Transaction and Bank Transaction ([LokOS SHG Transaction manual v2.3.5](https://cdn.lokos.in/lokos-in/documents/SHGTransactionV2.3.5.pdf)).
- Bookkeepers send profiles to the block for approval, and a LokOS member code is generated only after a member is approved ([LokOS profile approval manual](https://cdn.lokos.in/lokos-in/documents/2.Web%20User%20Manual%20Module%202-CBO%20Profile%20Approval%20%281%29.pdf)).
- States read LokOS through token-based APIs: Telangana's dashboard pulls SHG lists by block and details by code, while transactions arrive as uploaded T03 workbooks ([TG LokOS dashboard](https://lokos.telangana.gov.in/)).

### Entities

Names in quotes are LokOS's own labels. "Ours" marks fields LokOS does not show but Lekha Sakhi needs.

| Entity | Fields that mirror LokOS | Ours |
| --- | --- | --- |
| Location | State, district, block, gram panchayat and village, each with its LGD code | None |
| Community organisation: SHG, VO, CLF | Name; "Group Code"; type (new, revived, pre-NRLM, with tags for special types); formation date; promoted by; status and approval state (draft, uploaded, approved by block, rejected); "System Tag (other Id)"; address; parent VO and CLF | Internal id; profile version |
| SHG saving details | Meeting frequency; meeting day; compulsory savings amount; voluntary savings amount; interest rate on savings | Bylaws: loan rates, fines, approval limits, rounding, share-out rule |
| Bank account | Bank, branch, IFSC, account number, opening date, primary account flag | Number stored encrypted and shown masked; checked-by-passbook flag |
| Office bearer | Member, designation, signatory flag, from and to dates | Registered passkeys |
| Member | Name, relation's name, gender, date of birth or age; Aadhaar verification status; KYC "Document Type", "ID type" and number for "Other ID"; bank accounts; address; "Insurance" with "Validity/Maturity Date"; "Cadre category", "Cadre Role", joining and leaving dates; LokOS member code; status | Photo, spoken name variants, language, consent records, nominee, phone numbers, PIN hash, optional voiceprint |
| Meeting | Meeting number (automatic), meeting date, type: Regular or Cut-off | Verified flag, seal, recording device |
| Attendance | Present or absent for each member | Reason, late, paid through another member |
| Member transaction | Compulsory savings; voluntary savings; saving withdrawal with savings type and withdrawal type; loan repayment; other receipts with receipt type; other payments with payment type such as grant, donation or dividend; amount; mode: Cash, Bank or Online; bank and cheque or transaction number | Utterance id, confidence, read-back and confirmation events |
| Loan request | Member, loan amount, loan period, loan category, loan purpose, validity date | Appraisal result, group decision |
| Member loan | Fund source, amount disbursed, loan period, moratorium period, loan schedule, repayment history, rescheduling | Interest method, overdue bucket |
| Group transaction | Investments (institution, type, date, mode, amount); new borrowings (institution, SHG loan account number, effective date, fund source, type of loan, disbursal date, amount, interest rate, period, repayment frequency, moratorium); group loan repayment (institution, demand, paid today, mode, bank, cheque or transaction number); CC limit (account, sanction date, amount, sanction limit, interest rate, renewal date); receipt and income; fund, grant or advance received; expenditure and payment | Approval link for every outgoing amount |
| Bank and cash | For each bank: opening, paid, received, closing, transfers between banks; cash box: opening, in, out, closing, cash deposit or withdrawal | Counted cash and its explanation |
| Correction | From and to heads, transaction type, head, amount, institution or member, narration | Links to the reversed postings and the approval |
| Bank reconciliation | Cheque type and status | Matched statement row |

Entities with no LokOS twin: double-entry postings, proposals, approval signatures, seals, devices, consents, goals, scheme enrolments, income entries, disputes, utterances and meeting notes.

### Value lists kept identical

| List | Values |
| --- | --- |
| Meeting type | Regular, Cut-off |
| Attendance | Present, Absent |
| Mode of payment or receipt | Cash, Bank, Online |
| Paying or receiving institution | VO, CLF, SRLM, Bank, Others |
| Meeting frequency | Weekly, Fortnightly, Monthly |
| SHG type | New, Revived, Pre-NRLM ([NRLM MIS field notes](https://www.scribd.com/document/812084239/Notes-3)) |
| Savings types | Compulsory and voluntary, plus state types such as health savings and food-security savings ([Uttarakhand cut-off sheet](https://uksrlm.uk.gov.in/wp-content/uploads/2019/09/Cut-off-Trans-Sheet-Final.pdf)) |

### How the adapter works

1. Every record keeps our id and, once known, its LokOS code.
2. One versioned mapping file, `integrations/lokos/mapping.yaml`, maps each of our fields to a LokOS section, field and value list, and names the LokOS app version it was checked against.
3. Exports come first: a cut-off sheet for onboarding, a meeting workbook that follows LokOS's four meeting menus, and profile sheets for the bookkeeper or the state to upload.
4. When MoRD, Digital India Corporation or a state grants API access, the push and pull functions reuse the same map with a token per state.
5. A nightly check compares our totals with LokOS's, once reading is allowed, and flags any gap.

What to ask the state partner for at the start of a pilot: the LokOS data dictionary, the API specification and a test environment.

## Function map, server

The server is twenty Python packages under `backend/app/`, the core plus one per feature module, with jobs and routes beside them. Each has its own models, functions, tests and API router. The tables give every function its job, what it takes and gives, and the rules it must enforce.

### Conventions for every module

- **Money** is whole rupees as integers everywhere, as today; `rupees()` refuses fractions, negatives and amounts above the group's limit.
- **Ids** are ULIDs, so phones can create them offline and they still sort by time. Today's integer ids move to ULIDs in the first migration.
- **Writes** go through a service function that checks the role, records an audit row and, for money, goes through approvals.
- **Every refusal** returns an error code plus a phrase key, so the app can say the reason aloud.
- **Tests** live beside each module, and the ledger also gets property tests.

```
backend/app/
  core/          settings, ids, time, money, hashing, errors, phrases, database
  identity/      people, roles, passkeys, devices, sessions, consent, pins, voiceprints, recovery
  registry/      shg_vo_clf, members, office_bearers, bylaws, bank_accounts, locations, cutoff_import
  meetings/      schedule, lifecycle, attendance, agenda, turns, group_transactions, cash_check, seal, practice
  voice/         listen, speak, lang/<code>/, parse/, readback, llm_extract
  ledger/        accounts, postings, positions, books, statements, chain, seals, period_close, share_out
  loans/         products, requests, appraisal, schedule, disburse, allocate, overdue, reschedule, group_loans, cash_credit, credit_plan
  approvals/     proposals, policy, signatures, executor, pause
  bank/          transactions, passbook_scan, statements, reconcile, upi
  planner/       group_loan, goals, schemes/, reminders, sip_explainer, handoff
  livelihoods/   activities, income, lakhpati
  notes/         today's files
  assistant/     today's files
  reports/       passbook, receipts, grading, linkage_pack, statements, audit_pack, render
  federation/    dashboards, seal_inbox, cif, alerts
  notify/        whatsapp, sms, ivr, push, templates, preferences
  sync/          intake, validate, apply, pull, conflicts, snapshot
  integrations/  lokos/, account_aggregator/, aadhaar/, myscheme/, providers/
  trust/         verify, anchor, anomaly, disputes, data_rights, audit
  help/          practice, lessons
  jobs/          worker and schedules
  routes/v1/     one router per module
```

### core

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `get_settings` | Load configuration | Environment and vault → settings | Secrets only from the vault, never from the repo |
| `new_id` | Make a record id | Nothing → ULID text | Safe to call on a phone while offline |
| `now`, `today` | Give the time | Nothing → India time | Every stored time is timezone-aware |
| `rupees` | Validate an amount | Any value → whole rupees | Already exists in `ledger/engine.py`; moves here |
| `canonical_json` | Stable bytes for hashing and signing | Object → bytes | Sorted keys, UTF-8, no spaces |
| `sha256_hex` | Hash bytes | Bytes → hex text | Used by the chain, seals and proposals |
| `fail` | Raise a spoken error | Code, phrase key, status → error | Replaces today's `_error` helper in `main.py` |
| `say` | Build a spoken line | Language, phrase key, values → line | Already exists in `speak_numbers.py`; gains a language argument |
| `scope_for` | Limit data to her groups | Person → group ids | Sets the database's row-level security variable on every request |
| `audit` | Record who did what | Kind, actor, target, detail → audit row | Append-only; never stores amounts with names in logs |

### identity

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `register_person` | Create a person who can sign in | Name, optional phone → person id | One person can belong to several groups |
| `begin_passkey_registration` | Start adding her fingerprint key | Person, device → WebAuthn options | Requires user verification; the key stays on her phone |
| `finish_passkey_registration` | Save the public key | Attestation → credential | Checks origin, app id and challenge |
| `begin_signature` | Ask for a fingerprint over something exact | Person, purpose, payload hash → challenge | The challenge includes the payload hash, so she signs what she heard |
| `verify_signature` | Check a fingerprint signature | Assertion, expected hash → person, credential | Refuses reused challenges, wrong hashes and missing user verification |
| `bind_device` | Register a phone | Person, device key, app version → device id | Optional Play Integrity check; one active group phone per SHG |
| `revoke_device` | Retire a lost phone | Device, approval → done | Needs two office bearers and the CRP |
| `issue_session`, `refresh_session` | Sign-in tokens | Person, device, proof → tokens | Access token lasts 15 minutes; refresh bound to the device key |
| `grant_role`, `end_role` | Make or end an office bearer, bookkeeper or CRP | Person, group, role, resolution → role | Office-bearer changes need a group resolution and a quorum |
| `roles_of`, `can` | Answer "may she do this?" | Person, action, resource → yes or no | The single permission check every route calls |
| `record_consent` | Save spoken consent | Member, purposes, notice version, language → consent | Keeps the notice text version and the time she said "haan" |
| `withdraw_consent` | Stop a use of her data | Member, purpose → done | Triggers the data rights flow in `trust` |
| `set_pin`, `check_pin` | PIN for the voice line | Member, PIN → hash, or yes or no | Argon2id; locks after five wrong tries |
| `enrol_voice`, `check_voice` | Optional voice match | Audio → stored embedding, or a score | Advisory only; never approves money; anti-spoofing score required |
| `begin_recovery`, `approve_recovery`, `finish_recovery` | Replace a lost phone | Case, signatures → new device | Two office bearers plus the CRP; old keys revoked |
| `aadhaar_check` | Aadhaar face or fingerprint check through a partner | Member, partner token → verified and reference | Later stage; never stores the Aadhaar number |

### registry

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `create_group` | Create an SHG, VO or CLF profile | Profile fields → group in draft | Checks LokOS's required fields; the place must be a valid LGD code |
| `update_group` | Change a profile | Group, changes, actor → new version | Never overwrites; every version is kept |
| `submit_for_approval` | Mark ready for the block | Group → status "uploaded" | Mirrors LokOS's upload step |
| `record_lokos_code` | Store a LokOS code | Group or member, code, date → linked | Unique; changing it later needs an admin and an audit row |
| `add_member`, `update_member` | Member profile | Group, fields → member | Consent must exist first; only Aadhaar verification status is kept |
| `set_member_status` | Active, inactive, left or deceased | Member, status, reason, date → done | Leaving starts the settlement in `ledger` |
| `add_name_variant` | Teach another spelling of her name | Member, text → variant | Feeds the voice name matcher; replaces today's aliases column |
| `set_office_bearers` | Designations and signatories | Group, assignments, resolution → roles | Needs quorum; updates roles in `identity` |
| `set_bylaws` | Group rules | Group, rules, resolution → bylaws version | Has an effective-from date; old versions stay for recalculation |
| `bylaws_on` | Rules in force on a date | Group, date → bylaws | Every calculation calls this, never a cached value |
| `add_bank_account`, `set_primary_account` | SHG bank accounts | Group, account → account | Full number encrypted, masked everywhere else |
| `link_to_federation` | Attach an SHG to a VO, or a VO to a CLF | Child, parent → link | Both must be active |
| `find_location` | Search places | Text or codes → places | LGD list cached on the phone, refreshed monthly |
| `member_directory` | Members for the app | Group → names, photos, variants, roles | Cached on the phone for offline name matching |
| `import_cutoff_sheet` | Bring in an existing group's balances | Group, sheet → cut-off meeting draft | Each row is read back; the CRP verifies; office bearers seal it |

### meetings

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `plan_meetings` | Fill the calendar | Group, date range → planned dates | From the bylaws' frequency and meeting day |
| `open_meeting` | Start a meeting | Group, device, date, type → meeting and opening request | Next meeting number; only one open meeting per group |
| `confirm_opening` | Check the opening quorum | Meeting, signatures → verified or unverified | Three different office bearers who are present; two with a spoken reason |
| `mark_attendance` | Who came | Meeting, marks → attendance | Present or absent, reason, late |
| `build_agenda` | What this meeting must cover | Meeting → ordered list | Each member's dues, pending requests, group dues to the VO and bank, reminders |
| `dues_of` | What she owes today | Meeting, member → savings, instalment with interest, fines, arrears | Uses `bylaws_on` and the loan schedule |
| `start_turn` | Open her turn | Meeting, member → turn with dues | One active turn per device |
| `record_turn` | Save what she said | Turn, parsed amounts, utterance → pending entries | Today's `plan_entries` and `payment_from_total`; payment through another member allowed |
| `confirm_turn` | Her "haan" | Turn, confirmation → confirmed entries | Postings happen only now |
| `correct_turn` | Fix an amount before the seal | Turn, field, amount → reversal and new entry | Today's `correct` logic |
| `add_group_transaction` | Bank deposit, withdrawal, VO repayment, expense or grant | Meeting, kind, details → entry or proposal | Every outgoing amount becomes a proposal |
| `count_cash` | Check the cash box | Meeting, counted amount, note counts → difference | Today's `check_cash`; a difference needs a spoken reason before closing |
| `close_meeting` | End the money part | Meeting → closing cash and bank, notes draft, seal payload | Refuses while proposals wait or cash is unexplained |
| `seal_meeting` | Lock the meeting | Meeting, signatures → seal | Three office bearers by default; the seal goes to the federation |
| `meeting_summary` | Totals | Meeting → totals by head and member, cash and bank movement | Today's summary route, extended |
| `start_practice_meeting` | Training without touching the books | Group → practice meeting on copied data | Never reaches the ledger or LokOS |

### voice

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `listen` | Audio to text | Audio, language, what we expect → alternatives with confidence | On-device model first, then the server model, then a hosted API; audio is not stored |
| `speak` | Text to audio | Line, language, voice → audio | Fixed prompts come from cache; a warm female "Sakhi" voice by default |
| `language_pack` | Load a language | Code → phrases, lexicon, number words, voices | Today's `phrases_hi.json` and `lexicon_hi.json` move to `lang/hi/`; each language adds a folder |
| `normalize` | Clean text | Text, language → tokens | Today's `normalize.py` |
| `find_numbers` | Numbers in words and digits | Tokens, language → number spans | Today's `numbers.py` with ढाई, डेढ़, सवा, साढ़े, पौने; each language adds its own fractions |
| `parse_amounts` | Tag each amount as savings, repayment, fine or other | Text, members, language → tagged amounts | Today's `amounts.py`, plus voluntary savings and other receipts |
| `match_member` | Who was named | Text, directory → member and confidence | Today's `names.py`; below the threshold it asks again |
| `classify_intent` | What she wants | Text, context → intent | Today's `intents.py` and assistant `router.py`: payment, yes, no, correction, question, loan, withdrawal, goal, complaint, help |
| `llm_extract` | Understand a messy sentence | Text, schema, context → draft proposal | Only when rules fail; always read back; never sees a balance |
| `read_back` | Build the confirmation | Proposal, language → lines | Today's `read_back`; numbers in words and digits |
| `to_words` | Say a number | Number, language → words | Today's `to_hindi_words`, one per language |
| `dictate` | Free speech for notes and discussion | Audio → text | Wispr Flow or Sarvam; used for notes only, never for money |

### ledger

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `open_accounts` | Create the chart of accounts | Group → accounts | Cash; each bank account; each member's savings by type; each loan; interest, fine and other income; grants and revolving fund; CIF and bank loans payable; interest paid; expenses; investments; dividend payable; surplus |
| `post` | Write a journal entry | Lines, idempotency key, source → postings | Debits equal credits; whole rupees; open accounts only; extends the hash chain; one posting per key |
| `reverse` | Undo an entry | Posting, reason, approval → reversing entry | The original stays; after a seal it needs approval |
| `balance_of` | One account's balance | Account, date → rupees | Always computed from postings |
| `position_of` | Her full position | Member, date → savings by type, loans, interest due, fines due | Replaces today's `Balance` and `khata` |
| `cash_book`, `bank_book`, `loan_ledger`, `general_ledger` | The books auditors and LokOS expect | Group, period → rows | Same totals as the statements |
| `trial_balance`, `receipts_and_payments`, `income_and_expenditure`, `balance_sheet` | Statements | Group, period or date → statements | Tests check that they tie to each other |
| `verify_chain` | Prove nothing changed | Group, start → fine, or the first broken entry | Powers "Hisaab jaanchiye" |
| `seal_payload`, `store_seal` | Seal a meeting | Meeting → summary and last hash; signatures → seal | The payload includes the approved notes' hash |
| `daily_fingerprint` | One root for the day | Date → root over all seals | Sent to federations and published |
| `close_period` | Month or year end | Group, period → locked period and statements | Nothing can be posted inside a closed period |
| `propose_share_out` | Year-end dividend | Group, year → proposal with each share | Follows the bylaw rule; needs quorum; recorded as LokOS's dividend payment |
| `settle_member` | A leaving member's final account | Member → settlement proposal | Savings plus share, minus loans and dues |
| `rebuild_positions` | Recompute everything from postings | Group → positions | Audits and tests use it to prove every derived balance |

### loans

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `list_products` | Loan types the group offers | Group → internal, VO or CIF, bank term, cash credit | Rate, longest period, interest method, frequency and moratorium from the bylaws or the lender |
| `request_loan` | Record a request | Member, amount, purpose, period, category, validity date, utterance → request | LokOS's loan request fields; read back before saving |
| `appraise` | Check eligibility and explain | Request → eligible or not, with reasons | Months in the group, attendance, savings, overdue, fund available, the bylaw limit, and repayment capacity from her income diary |
| `record_group_decision` | The group's answer | Request, decision, tally, meeting → approved or declined | The bookkeeper enters the tally and the app reads it back to the group |
| `propose_disbursement` | Prepare the payment | Approved request, fund source, terms → proposal | Goes to `approvals`; never posts directly |
| `disburse` | Pay out after approval | Approved proposal → loan, postings, schedule | Only the approvals executor may call it |
| `make_schedule` | Instalment plan | Loan, method, frequency, moratorium → instalments | Declining balance by default, flat if the bylaws say so |
| `split_repayment` | Interest and principal | Loan, amount, date → split | Overdue first, then interest, then principal; today's `split_repayment` and `interest_due` |
| `overdue_of` | How late | Loan, date → days late, amount, bucket | Buckets: on time, 1–30, 31–90, over 90 days |
| `reschedule` | New terms | Loan, terms, approval → new schedule | Old schedule kept; LokOS's member loan rescheduling |
| `close_loan`, `write_off` | End a loan | Loan, approval, resolution → closed | A write-off needs all three office bearers and a resolution |
| `record_group_borrowing` | A loan to the group from the VO, CLF or bank | Group, borrowing details → group loan | LokOS's "New Borrowings" fields |
| `group_dues` | What the group owes today | Group, date → demand by lender | Feeds the agenda |
| `repay_group_loan` | Pay the VO or bank | Group loan, amount, mode, account, reference → proposal | Outgoing money needs approval |
| `cash_credit_status` | Cash credit limit | Group → limit, drawing power, used, renewal date | LokOS's CC limit fields |
| `subvention_estimate` | Interest the group may get back | Group, period → estimate | Labelled an estimate until the bank confirms it |
| `credit_plan` | Micro Credit Plan | Group → each member's planned need and purpose | Attached to bank and VO loan applications |

### approvals

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `create_proposal` | Ask for approval | Kind, payload, requester, meeting → proposal | Stores the payload hash and an expiry |
| `required_approvals` | Who must sign | Kind, payload, bylaws → roles, count, member consent, resolution | One versioned rules table |
| `add_signature` | Accept one office bearer's signature | Proposal, signed assertion → signature | The requester cannot sign; one signature per person; the signer must be present |
| `proposal_status` | Where it stands | Proposal → waiting, approved, rejected or expired | Shown and spoken on every phone involved |
| `execute` | Do the approved thing, once | Proposal → result | Calls the owning module's executor; safe to retry |
| `reject` | Say no | Proposal, signer, reason → rejected | The reason is spoken to the group |
| `expire_old` | Clear stale proposals | Time → expired proposals | A job runs it every few minutes |
| `pause_money`, `resume_money` | Emergency stop | Group, signers → paused or resumed | One office bearer pauses; two resume |
| `explain` | Why the rules decided this | Decision → spoken lines | Answers "kyun?" |

### bank

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `record_bank_transaction` | Deposits, withdrawals, transfers, charges, interest | Account, type, amount, date, mode, reference, meeting → entry or proposal | Withdrawals and transfers are proposals |
| `scan_passbook` | Read a passbook photo | Image → candidate rows | OCR plus a date and amount parser; each row is read back before use |
| `import_statement` | Bank statement | File now, Account Aggregator data later → rows | Account Aggregator only through a licensed partner |
| `reconcile` | Match the books to the bank | Account, period → matched, unmatched, reconciliation statement | LokOS's bank reconciliation with cheque type and status |
| `check_balance` | Passbook balance against the books | Account, stated balance → difference | A difference opens a task for the treasurer |
| `upi_request` | Let a member pay by UPI | Member, amount → UPI link or QR to the SHG account | Only where the SHG's bank gives the account a UPI address |
| `match_upi_credit` | Credit her savings | Bank reference → proposed entry | She hears it and says "haan" before it counts |

### planner

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `loan_readiness` | How much more the group must save for its next bank loan | Group, loan cycle → savings now, likely loan size, gap, amount per member per meeting | Multiples and floors from the RBI master circular, kept in a dated rules file; always said as an estimate, the bank decides |
| `fund_readiness` | Readiness for the revolving fund and the VO's community investment fund | Group → funds it may qualify for and what is missing | Checks the Panchasutra from the books: regular meetings, savings, internal lending, repayment and up-to-date accounts |
| `create_goal` | Her own savings goal | Member, kind, amount, target date, utterance → goal | Kinds: a scheme premium, a child's education, house repair, an animal, an emergency fund, an SIP; read back before saving |
| `goal_plan` | How much to put in each meeting | Goal, bylaws, where it is kept → amount per meeting with and without interest | Rounds up to whole rupees |
| `goal_progress` | Saved, still needed, on track or not | Goal, date → numbers and one spoken line | Spoken in her turn only if she chose that |
| `change_goal`, `close_goal` | Edit or finish a goal | Goal, changes → new version | History kept |
| `scheme_rules` | One scheme's rules | Scheme, date → who can join, amount, dates, documents, where to apply | One dated file per scheme in `planner/schemes/`, each with its source link; a person reviews every change |
| `match_schemes` | Schemes she may be able to join | Member, date → schemes, each with its reason | Uses only what she has shared; says "you may be eligible; the bank or office decides" |
| `premium_calendar` | When money must be ready | Member, enrolments → dates and amounts | The two insurance premiums are auto-debited once a year before the cover year starts on 1 June; the pension scheme is monthly |
| `record_enrolment` | She joined a scheme | Member, scheme, date, optional proof photo → enrolment | Fills LokOS's insurance type and validity date |
| `explain_sip` | What an SIP is | Amount, years → spoken explanation with a range of outcomes and the risk | Education only: no fund names, no promised returns; personal advice is a referral |
| `refer` | Send her to the right desk | Member, need → referral to the bank branch, a BC agent, the post office or a registered distributor or adviser | Records her consent; no commission passes through Lekha Sakhi |
| `refresh_rates` | Keep rates current | Quarter → new rules version waiting for review | Small savings rates change every quarter |

### livelihoods

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `add_activity` | What she does for income | Member, kind, start date → activity | Kinds from a list: farming, dairy, goats, poultry, tailoring, a shop and others |
| `log_income` | Spoken income and expense diary | Member, activity, amount, in or out, date, utterance → entry | Her own record, never the group's books; only she and people she allows can see it |
| `income_summary` | Her net income | Member, period → income, costs and net by activity | Used in a loan appraisal only with her consent |
| `lakhpati_progress` | Progress towards the Lakhpati Didi mark | Member → yearly household income estimate, gap, seasons covered | The mark is a household income of ₹1 lakh a year or more, averaging over ₹10,000 a month across at least four seasons or business cycles |
| `livelihood_plan` | A plan to grow her income | Member, activity → steps, money needed, linked loans and schemes | The AI drafts, she hears it and decides; nothing is applied for automatically |
| `aajeevika_export` | Share her income record with the Digital Aajeevika Register, which LokOS keeps | Member, period → rows for the Digital Aajeevika Register | Only with her consent; the format is confirmed with the state first |

### notes

Today's notes module stays as it is: builder, checker, Gemini client, prompt, read-back, schema and template. Four changes:

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `draft_notes` | Today's draft, in the group's language | Meeting, utterances → draft notes | Same checker; every number comes from the ledger, never from the model |
| `record_resolution` | A decision as a numbered resolution | Meeting, words, tally → resolution | Each resolution links to the proposal it approved |
| `approve_notes` | Today's approval, now signed | Notes, signatures → approved notes | The notes' hash goes into the meeting seal |
| `notes_in_language` | Notes in another language | Notes, language → text and audio | For members who speak a different language |

### assistant

Today's assistant stays: agent, router, service, summarizer and tools. The change that matters is that it can no longer move money.

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `ask` | Today's question answering | Question, asker, context → spoken answer | Reads only what the asker may see; every number comes from a module function, never from the model |
| New read-only tools | `my_position`, `my_goals`, `next_due`, `loan_eligibility`, `scheme_info`, `explain_entry`, `group_health`, `check_books` | Question → facts from the owning module | One tool per question type; the model only picks the tool and phrases the answer |
| `propose_action` | Today's, now creating a proposal | Intent, details → proposal | Goes through `approvals`; today's `apply_action` is deleted |
| `cannot_answer` | Today's honest fallback | Question → "I don't know, ask the bookkeeper" | Kept as is |

### reports

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `member_passbook` | Her passbook | Member, period, language → PDF and a spoken summary | Savings by type, loans, interest and fines; a footer with the chain hash so anyone can check it |
| `turn_receipt` | Receipt after her turn | Turn → WhatsApp message and voice note | Sent only if she agreed; amounts go by WhatsApp or voice, never by SMS |
| `meeting_minutes` | The meeting record | Meeting → PDF with attendance, totals, resolutions and signatures | The record banks and VOs ask to see |
| `grading_scorecard` | How the group would score | Group → scores on the Panchasutra and the bank's grading items, with reasons | Says what to fix before a bank visit |
| `linkage_pack` | Papers for a bank loan | Group → resolution, Micro Credit Plan, statements, scorecard, member list | One PDF bundle to print or share |
| `monthly_report` | For the VO and the block | Group, month → report | Same totals as LokOS exports |
| `annual_accounts` | Year-end statements | Group, year → receipts and payments, income and expenditure, balance sheet | Signed off in the year-end meeting |
| `audit_pack` | For an auditor | Group, period → books, statements, seals, chain proof, correction log | Read-only |
| `render_pdf` | Make the PDFs | Template, data, language → PDF | WeasyPrint with Devanagari and other Indian-script fonts |

### federation

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `vo_dashboard` | The VO's view of its SHGs | VO → per SHG: last meeting, seal, cash gaps, overdue, scorecard, alerts | Group totals; member details only where the SHG agreed |
| `receive_seal` | Take in an SHG's meeting seal | Seal → stored and checked | Checks the signatures and that it follows the previous seal |
| `request_cif`, `approve_cif`, `disburse_cif`, `collect_cif` | Community investment fund from VO to SHG | Request → loan to the SHG and its repayments | The VO's own office bearers approve under the same quorum rules |
| `raise_alert` | Tell the VO about a problem | Rule hit → alert with the SHG, the reason and a next step | Missed meetings, cash gaps, unusual entries, overdue loans |
| `clf_dashboard` | The same view one level up | CLF → its VOs and their SHGs | Totals only |

### notify

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `send` | One message | Person, template, values, channel → message id | Only with consent; WhatsApp through an approved provider; SMS only with a DLT-registered sender and template |
| `plan_reminders` | Reminders before meetings and dues | Group → scheduled messages | Quiet hours respected; one reminder per need |
| `balance_call` | Balance on any phone | Caller, PIN → spoken balance | Also a missed call that rings her back |
| `send_voice_note` | Receipt as a voice message | Turn, language → audio message | For members who do not read |
| `set_preferences` | Channel, language and time | Member, choices → preferences | Changeable by voice |

### sync

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `accept_events` | Take a batch from a phone | Device, signed events → accepted and refused, each with a reason | Checks the device signature, sequence, previous hash and idempotency key; re-runs every rule on the server |
| `apply_event` | Turn an event into postings or a proposal | Event → result | Same code path as an online request |
| `changes_since` | Send updates down | Device, cursor → changes | Only that group's data |
| `resolve_conflict` | Two phones changed the same thing | Conflict → result, or a task for the bookkeeper | Money events never merge automatically; profile edits keep the latest version with history |
| `device_snapshot` | Set up a new phone | Group → encrypted snapshot | Only after the device is bound |

### integrations

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `lokos_mapping` | Load the field map | LokOS app version → map | One versioned file; a test fails if a field is unmapped |
| `lokos_export_cutoff`, `lokos_export_meeting`, `lokos_export_profiles` | Files in LokOS's layout | Group, period → workbook | Checked against saved sample files in tests |
| `lokos_push`, `lokos_pull` | API calls once access is granted | Records → LokOS codes and status | One token per state; retries with backoff; never blocks a meeting |
| `lokos_compare` | Do our totals match LokOS's? | Group → differences | Nightly, once read access exists |
| `aa_consent`, `aa_fetch` | Bank statements through the Account Aggregator network | Group, consent → statement | Only through a regulated partner registered to receive the data |
| `aadhaar_partner` | Aadhaar face or fingerprint check | Member, purpose → yes or no and a reference | Later stage, through an approved authentication agency |
| `scheme_links` | Official pages and forms for a scheme | Scheme → links | myScheme and ministry pages |
| `speech_providers`, `llm_providers` | One adapter per provider, with fallbacks | Request → result | Spending limits; only the words the task needs leave the server; zero-retention terms preferred |

### trust

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `check_books` | The "Hisaab jaanchiye" button | Group → fine, or the first problem in plain words | Runs `verify_chain` and checks every seal |
| `publish_daily_fingerprint` | Make tampering visible outside | Date → root sent to VOs and to an append-only public log | Holds hashes only, never data |
| `scan_anomalies` | Spot unusual patterns | Group, period → flags with reasons | Cash gaps, many corrections, long runs of identical amounts, payments credited to absent members, loans to office bearers above the bylaw limit |
| `open_dispute`, `resolve_dispute` | A member disagrees with her record | Member, entry, her words → case; decision → correction or closure | Settled in a meeting and read aloud |
| `data_request` | Her rights over her data | Member, request → result | Access, correction, nominee, erasure; erasure removes personal details but keeps the financial entries the law requires |
| `incident` | Handle a breach | Event → steps and reports | CERT-In within 6 hours; the Data Protection Board and affected members as the DPDP Rules require, with the full report to the Board within 72 hours |

### help

| Function | Job | Takes → gives | Rules |
| --- | --- | --- | --- |
| `lesson` | Short spoken lessons with pictures | Topic, language → audio and images | Topics such as interest, the seal and a fingerprint approval |
| `help_here` | Say "madad" on any screen | Screen, language → spoken help for that screen | Works offline from cached audio |

The practice meeting lives in `meetings`.

After each update, a short spoken "what's new" note plays once, in her language.

### jobs

One worker runs scheduled and queued jobs from the same PostgreSQL database.

| When | Jobs |
| --- | --- |
| Every few minutes | Expire stale proposals, send due messages, retry LokOS pushes |
| Hourly | Anomaly scan, sync health check |
| Nightly | Verify every chain, publish the daily fingerprint, LokOS exports and comparison, encrypted backups |
| Monthly | Monthly reports, a test restore of a backup, key rotation check |
| Quarterly | Draft new rates and scheme rules for review |

### routes

- Every module gets one router under `/api/v1/<module>/`, generated into the OpenAPI spec the app's client is built from.
- Every route except health needs a device-bound token, and every write needs an idempotency key.
- Rate limits apply per device and per person, with stricter limits on sign-in and recovery.

## Function map, app

The app stays today's React, Vite and TypeScript code, wrapped by Capacitor into one Android app. It shows meeting mode on the group phone, her own space on her phone, and the console in a browser. Today's turn machine, screens and components carry over; new folders add the phone's native features, offline storage and the new screens.

```
frontend/
  android/          Capacitor Android project
  src/
    app/            shell, routing by role and device mode, providers
    api/            client generated from the server's OpenAPI spec
    native/         passkeys, secure storage, encrypted database, scanner, push, device key
    offline/        event log, outbox, pull, local balances, meeting lock
    voice/          today's files, plus on-device listening and speaking, and language packs
    flow/           today's machines, plus quorum, request, cash count, seal and approval
    screens/
      meeting/      group phone
      me/           her own phone
      console/      bookkeeper, CRP, federation, admin
      shared/       help, settings, consent, language
    components/     today's components plus new ones
    i18n/           phrases, number words and formats per language
    design/         tokens, icons, motion, sounds
```

### Group phone screens

| Screen | What she sees and hears | Server functions |
| --- | --- | --- |
| Home | The next meeting, the last seal and one big "start meeting" button | `open_meeting` |
| Quorum | Three rings fill as each office bearer approves on her own phone; offline, phones swap QR codes | `confirm_opening` |
| Attendance | Today's photo tiles; tap, or say "present" | `mark_attendance` |
| Agenda | What today covers, read aloud | `build_agenda` |
| Turn | Today's turn screen: her photo, her dues spoken, she speaks, the app reads it back, she says "haan" | `start_turn`, `record_turn`, `confirm_turn` |
| Requests | Each loan or withdrawal request with its appraisal reasons spoken, then the tally of hands | `request_loan`, `appraise`, `record_group_decision` |
| Group money | Bank deposits, VO repayments, expenses and grants | `add_group_transaction` |
| Cash count | A note counter (500, 200, 100, 50, 20, 10 and coins) that totals itself and speaks any difference | `count_cash` |
| Notes | Today's notes screen, read aloud section by section | `draft_notes`, `approve_notes` |
| Close and seal | Totals, three fingerprints, then a seal stamp | `close_meeting`, `seal_meeting` |
| Receipts | Each member's receipt sent by WhatsApp voice note or shared on screen | `turn_receipt` |

### Her own phone screens

| Screen | What she sees and hears | Server functions |
| --- | --- | --- |
| My khata | Savings by type, her loan and next due date; tap any number to hear it | `position_of` |
| My loan | Schedule, next instalment, amount left | `make_schedule`, `overdue_of` |
| My goals | Goal cards with a filling gullak, the amount per meeting and the date | `goal_plan`, `goal_progress` |
| Schemes for me | Schemes she may qualify for, with cost, deadline and where to go | `match_schemes`, `premium_calendar` |
| Ask Sakhi | Hold to ask a question | `ask` |
| Approvals | Office bearers only: what is being approved, spoken, then her fingerprint | `proposal_status`, `add_signature` |
| My income | Optional voice diary of income and costs | `log_income`, `income_summary` |
| Messages | Receipts, reminders and replies | `send` |
| Privacy | What is shared and with whom; consent, withdrawal and nominee | `record_consent`, `data_request` |
| Language and voice | Language, voice speed, text size | `set_preferences` |

### Console screens

| Who | Screens |
| --- | --- |
| Bookkeeper | Meetings, corrections waiting for approval, bank reconciliation, passbook scan review, reports, LokOS exports |
| CRP | Her groups, cut-off import, opening balance checks, phone recoveries, bank and scheme hand-offs |
| Federation | VO and CLF dashboards, seal inbox, CIF lending, alerts, escalated disputes |
| Admin | Profile approvals, message templates, rate and scheme rule reviews, language packs, support access with two-person approval |

### Client functions

| Area | Function | Job | Rules |
| --- | --- | --- | --- |
| offline | `appendEvent` | Write an event to the local log | Each event carries the device id, a sequence number, the previous event's hash and the device's signature |
| offline | `flushOutbox` | Send waiting events | Retries with backoff; safe to send twice |
| offline | `pullChanges` | Fetch what changed on the server | Scoped to her groups |
| offline | `localPosition` | Balances computed on the phone | Labelled "as of last sync" when not synced |
| offline | `meetingLock` | One phone writes a meeting | Other phones can only view it |
| native | `registerPasskey` | Create her key on her phone | Android Credential Manager through the WebView or a Capacitor plugin |
| native | `signWithFingerprint` | Sign a proposal | The challenge carries the proposal's hash |
| native | `qrApproval` | Approve without internet | Signed approval passed by QR; the server checks it on sync |
| native | `secureStore` | Keep tokens and keys | Android Keystore |
| native | `openDatabase` | Encrypted local database | SQLite with SQLCipher |
| native | `scannerCapture` | Fingerprint scanner for members without smartphones | Later stage, through the scanner's registered device service |
| voice | `listen` | On-device listening | sherpa-onnx with voice activity detection; falls back to the server |
| voice | `speak` | On-device or cached speech | Fixed lines pre-recorded per language |
| voice | `parseLocal` | Understand amounts and names offline | TypeScript port of the Python parser, tested on the same fixture file |
| voice | `speakerCheck` | Optional voice match | Advisory only |
| flow | `turnMachine` | Today's turn machine | Unchanged |
| flow | `quorumMachine`, `requestMachine`, `cashCountMachine`, `sealMachine`, `approvalMachine` | One state machine per step | Pure functions with tests, like today's `reduce` |
| i18n | `t`, `formatRupees`, `numberWords` | Words and numbers in her language | Indian digit grouping (1,25,000) |

## Changes to the existing repo

Most of today's code survives: the parser, the ledger rules, the notes pipeline, the turn machine and the screens move into the new modules instead of being rewritten. Five things go: the SQLite file, money applied on a single "haan", the demo reset in production, the CSV export and the old Bolti Bahi names.

### Server

| Today | Change | Becomes |
| --- | --- | --- |
| `backend/app/models.py` | Split by module | `registry` (Group becomes the SHG profile; Member), `meetings` (Meeting, Attendance), `ledger` (Transaction becomes Posting against accounts), `approvals` (Action becomes Proposal plus Signature), `trust` (Event becomes the hashed audit log), `voice` (Utterance), `notes` (MeetingNotes) |
| `backend/app/db.py` | Replace | `core/database.py`: PostgreSQL, Alembic migrations, row-level security; today's append-only triggers rewritten for PostgreSQL |
| `backend/app/main.py` | Slim down | App setup, middleware for auth, request ids and rate limits, and the `/api/v1` mount; `_error` moves to `core/errors.py` |
| `backend/app/settings.py`, `schemas.py` | Split | `core/settings.py` reading secrets from the vault; one `schemas.py` per module |
| `backend/app/ledger/engine.py` | Split | `rupees` to `core/money.py`; `interest_due` and `split_repayment` to `loans`; `plan_entries`, `payment_from_total`, `normalise_payment` and `unusual_reasons` to `meetings/turns.py`; `confirm`, `apply_confirmed` and `correct` to `ledger/postings.py`; `Balance` and `khata` to `ledger/positions.py`; `plan_fund_action` to `approvals` |
| `backend/app/ledger/reconcile.py` | Move | `meetings/cash_check.py` |
| `backend/app/language/` | Rename and grow | `voice/parse/` (amounts, intents, names, normalize, numbers), `voice/readback.py` (from `speak_numbers.py`), `voice/lang/hi/` (the lexicon and phrase files), one folder per new language |
| `backend/app/notes/` | Keep and extend | Resolutions, signing and other languages |
| `backend/app/assistant/` | Keep and change | `apply_action` deleted; `propose_action` creates proposals; read-only tools added |
| `backend/app/export/csv_export.py` | Replace | `reports` and `integrations/lokos` |
| `backend/app/routes/` | Move | `routes/v1/`, one router per module, auth on every route; `speech`, `understand` and `utterances` join the voice router; `transactions` splits between meetings and ledger; `demo` becomes practice mode, off in production |
| `backend/app/seed.py`, `backend/seed/` | Keep | Practice-meeting data and test fixtures |
| `backend/tests/` | Keep and regroup by module | Adds ledger property tests, a fixture corpus per language shared with the app, and API tests per role |

### App

| Today | Change | Becomes |
| --- | --- | --- |
| `frontend/src/App.tsx` | Grow | `app/`: the shell with routing by role and device mode |
| `frontend/src/api/` | Generate | Client and types generated from the OpenAPI spec, so they never drift |
| `frontend/src/flow/` | Keep | Today's turn and notes machines plus the new ones; the turn machine also drives offline meetings |
| `frontend/src/screens/` | Regroup | `meeting/` gets Home, Attendance, MemberGrid, Turn, NotesScreen and Summary (which becomes close and seal); `console/` gets Members, Setup and Ledger; `shared/` gets Settings; `me/` is new |
| `frontend/src/voice/` | Keep and add | The browser listener stays for the console; `voice/sherpa/` adds on-device listening and speaking for Android; the speaker gains cached audio |
| `frontend/src/components/` | Keep and restyle | Same components on the new design tokens; the keypad fallback stays |
| New | Add | `android/`, `native/`, `offline/`, `i18n/`, `design/` |

### Repo root

| Today | Change | Becomes |
| --- | --- | --- |
| `Dockerfile` | Split | One image run as the API and as the worker |
| `docker-compose.yml` | Grow | api, worker, postgres, caddy for TLS, openbao for keys, object storage; the `bolti-data` volume renamed |
| `.github/workflows/ci.yml` | Keep and add | Today's backend, frontend and fresh-start jobs, plus an Android build, a migration check, security scans and a software bill of materials |
| `docs/` | Keep and add | Decision records and one README per module |
| `CLAUDE.md` | Rewrite | Module boundaries, the six rules and test commands, for coding agents |
| `.env.example` | Shrink | Secrets move to the vault; only non-secret settings stay |

## Tech stack

The stack keeps what the repo already uses and adds open-source parts with permissive licences, self-hosted in India wherever member data is involved. Paid services sit behind adapters so each can be swapped.

| Layer | Choice | Licence | Why |
| --- | --- | --- | --- |
| Android app | Capacitor around today's React, Vite and TypeScript app | MIT | Reuses today's code and reaches passkeys, the keystore and storage |
| Interface | React 19, Tailwind CSS 4 and lucide icons, as today, plus our own icon set | MIT, MIT, ISC | Already in the repo |
| Phone database | SQLite with SQLCipher through `@capacitor-community/sqlite` | MIT, BSD-style | Encrypted offline event log |
| Fingerprint sign-in | Android Credential Manager passkeys, with WebAuthn in the WebView from `androidx.webkit` 1.12 | Apache 2.0 | The fingerprint never leaves her phone |
| Listening on the phone | sherpa-onnx: speech recognition, voice activity detection, keyword spotting, optional speaker check | Apache 2.0 | Runs offline on entry-level phones |
| Speaking on the phone | Pre-recorded clips for fixed lines; Android's speech engine for names and amounts | Part of Android | Works offline once the language's voice is downloaded |
| Listening on the server | IndicConformer self-hosted; Sarvam and Bhashini as hosted back-ups; Wispr Flow for dictated notes | MIT; paid; government service; paid | Better accuracy when the phone is unsure |
| Recorded voice lines | Indic Parler-TTS to generate the fixed lines in each language | Apache 2.0 | One warm voice across 21 languages |
| Language model | Gemini, as today, behind an adapter, on terms that keep no data | Paid | Notes drafts and messy sentences only |
| API | FastAPI, Pydantic, SQLModel and SQLAlchemy, as today | MIT | Already in the repo |
| Database | PostgreSQL with row-level security; Alembic migrations | PostgreSQL licence, MIT | One database for books, events and jobs |
| Jobs | procrastinate, a PostgreSQL-backed task queue | MIT | No separate broker to run |
| Passkey checks | py\_webauthn | BSD-3 | Maintained WebAuthn verification |
| Cryptography | Python `cryptography`; `argon2-cffi` for PINs | Apache 2.0 or BSD; MIT | Standard, audited primitives |
| Keys and secrets | OpenBao, or the cloud's key service in an Indian region | MPL 2.0 | Keys live outside the database |
| Web server | Caddy with automatic TLS | Apache 2.0 | TLS 1.3 by default |
| PDFs | WeasyPrint with Noto fonts | BSD-3, OFL | Devanagari and other Indian scripts render correctly |
| Passbook reading | Tesseract with Hindi data, or PaddleOCR | Apache 2.0 | Both run on our servers |
| Infrastructure | OpenTofu; Docker Compose for pilots | MPL 2.0 | Open-source fork of Terraform, which moved to a business source licence |
| Monitoring | OpenTelemetry, Prometheus, Grafana; GlitchTip for errors | Apache 2.0; Apache 2.0; AGPL-3.0; MIT | Self-hosted, so logs stay in India |
| Tests | pytest with Hypothesis; Vitest; Playwright | MIT; MPL 2.0; MIT; Apache 2.0 | Property tests for money, browser tests for the console |
| Security scans | Semgrep CE, Bandit, pip-audit, gitleaks, MobSF | LGPL-2.1, Apache 2.0, Apache 2.0, MIT, GPL-3.0 | Run in CI only, never shipped |
| Hosting | A cloud region in India; a MeitY-empanelled cloud for state deployments | None | Data stays in India |

**Held for later, if scale asks for it:** OPA or Cedar if approval rules outgrow one table; Temporal for long multi-step workflows; TigerBeetle if one ledger serves a whole state; Apache Fineract if a federation wants a full core banking system; Trillian for a public transparency log; Valkey if a cache is ever needed. All are Apache 2.0, MIT or BSD.

**Left out on purpose:** a blockchain, for the reasons in the earlier plan, and any service that stores member data outside India.

## Security, privacy and compliance

Security lives inside the functions above, not around them. Each risk below names the function that stops it, so a coding agent building that function also builds its defence.

### Risks and the functions that stop them

| Risk | What stops it | Where |
| --- | --- | --- |
| Someone approves in another woman's name | A passkey on her own phone, user verification required, a challenge tied to the proposal's hash, and the requester barred from signing | `verify_signature`, `add_signature` |
| A shared phone's fingerprint is used by others | Shared phones never hold approval keys; a fingerprint only unlocks the key on its owner's phone | `bind_device` |
| The AI or a bug moves money | Every outgoing amount is a proposal; only the approvals executor can disburse or withdraw; the assistant has no write tools | `execute`, `ask` |
| A request is replayed or sent twice | Idempotency keys, single-use challenges, event sequence numbers | `post`, `accept_events`, `verify_signature` |
| Someone quietly edits the books | Append-only postings, the hash chain, signed seals, the daily fingerprint at the federation, and "Hisaab jaanchiye" | `post`, `seal_meeting`, `check_books` |
| Someone at Lekha Sakhi reads member data | Row-level security, field encryption with keys in the vault, two-person and time-limited support access, every read logged | `scope_for`, `audit` |
| A phone is lost or stolen | Encrypted local database, keys in the Android Keystore, remote revocation, recovery by two office bearers and a CRP | `revoke_device`, `begin_recovery` |
| A recorded voice is played back | Voice match never approves money and needs an anti-spoofing score | `check_voice` |
| Someone listens on the network | TLS 1.3 and certificate pinning in the app | Web server, `native` |
| Spoken words or notes trick the model | Model output is only a draft checked by fixed rules; its tools are read-only; numbers come from the ledger | `llm_extract`, notes checker |
| Data loss or a breach | Encrypted backups in India, a monthly restore test, an incident runbook | `jobs`, `incident` |

### Cryptography

| Use | Algorithm |
| --- | --- |
| Data in transit | TLS 1.3 with AES-256-GCM or ChaCha20-Poly1305 |
| Passkey and device signatures | ECDSA on P-256, the algorithm most passkeys use |
| Hash chain and seals | SHA-256 over canonical JSON |
| Sensitive fields | AES-256-GCM, with data keys wrapped by keys in the vault and rotated |
| PINs | Argon2id |

### Privacy

- **Consent by voice.** The notice is read in her language; her "haan", the notice version and the time are stored, and she can withdraw at any time.
- **Collect less.** No Aadhaar numbers, no audio, KYC numbers masked, and her income diary visible only to her and to people she allows.
- **Stored in India.** Databases, backups and logs stay in India. A hosted speech or language model outside India sees only the words of one request, under terms that keep nothing, and never a balance or an ID number.
- **Her rights.** Access, correction, erasure and a nominee, all by voice; erasure removes personal details but keeps the money records the law requires.
- **Spoken only to her.** Her balance is said aloud on the group phone only during her own turn.

### Rules that apply

| Rule | What it asks | How Lekha Sakhi meets it |
| --- | --- | --- |
| DPDP Act and DPDP Rules, notified 13 November 2025 | Notice and consent, security safeguards, breach reporting, data rights; most duties apply from 13 May 2027 | The privacy functions above; registered consent managers, which start on 13 November 2026, can be added later |
| Aadhaar Act and the 2025 good-governance amendment rules | No storing Aadhaar numbers; authentication only through an approved agency | Only the verified status is kept; `aadhaar_partner` comes later |
| RBI authentication directions, in force from 1 April 2026 | Digital payments need two authentication factors; biometrics may be device-native or Aadhaar-based | Lekha Sakhi moves no money itself, but approvals already pair her phone with her fingerprint |
| RBI FREE-AI framework, August 2025 | Human oversight and explanations for AI in finance | The AI proposes, people approve, and "kyun?" explains every decision |
| SEBI investment adviser rules, amended December 2024 | Advice needs registration, and AI use must be disclosed | Lekha Sakhi only explains and refers |
| CERT-In directions | Report incidents within 6 hours and keep system logs for 180 days in India | `incident` and the log retention settings |
| TRAI DLT rules | SMS senders, headers and templates registered, with consent | `send` uses only registered templates |

Before any pilot, the app is tested against OWASP MASVS and the whole system gets an outside penetration test.

## Design system

Lekha Sakhi should feel like a trusted didi with a neat register: calm, warm and clear. Every screen must work for a woman who does not read, so each one leads with voice, then a picture, then the number, and only then words.

### Principles

- **Speak first.** Each screen says its one main point when it opens, and any number on screen can be tapped to hear it.
- **One task, one big button.** The main action sits at the bottom within thumb reach; touch targets are at least 56 dp.
- **Faces, not lists.** Members appear as photo tiles with a coloured ring for their status.
- **Never colour alone.** Every status pairs a colour with an icon and a sound.
- **Same place, same thing.** The mic, help and back buttons never move.
- **Forgiving.** Anything can be corrected before the seal, and nothing on screen scolds.

### Visual language

| Element | Choice |
| --- | --- |
| Type | Noto Sans Devanagari or Mukta for Indian scripts and Noto Sans for Latin, all under the open font licence; body text 18 sp or larger, amounts 32 sp or larger |
| Numbers | Indian grouping (₹1,25,000), with digits in the script she chooses |
| Colour | A warm off-white base and one deep indigo for actions; green for done, amber for waiting and brick red for a problem, always with an icon; text contrast at least 4.5 to 1 |
| Icons | Drawn from village life: a gullak for savings, a rupee note for cash, a bank building, a hand holding a coin for loans, an umbrella for insurance, a sprout for goals, a shield for approvals, a stamp for the seal |
| Member tiles | Photo with a ring: empty before her turn, green when paid, amber when part-paid; absent members dimmed with a small house icon |
| Motion | A coin drops into the gullak when savings are confirmed, rings fill as approvals arrive, a stamp lands on the seal; all off when the phone asks for reduced motion |
| Sound | Three soft chimes: heard, saved, needs attention; no buzzers |
| Low light | A dim mode for evening meetings and a high-contrast mode |

### The Sakhi voice

Sakhi speaks like an elder sister who is good with numbers: a warm female voice, short sentences, respectful "aap", the member's name first, numbers in words, and a reason with every "no". Speed can be changed, and "phir se" repeats the last line.

| Moment | Sakhi says | Meaning |
| --- | --- | --- |
| Her turn starts | नमस्ते सुनीता दीदी। आज आपकी बचत सौ रुपये है। | Hello Sunita didi. Your savings today are one hundred rupees. |
| Read-back | बचत सौ, किस्त पाँच सौ। सही है? | Savings one hundred, instalment five hundred. Is that right? |
| Cash short | गिनती में बीस रुपये कम हैं। एक बार फिर गिन लें? | The count is twenty rupees short. Shall we count once more? |
| A no, with its reason | यह कर्ज़ अभी नहीं हो सकता, क्योंकि समूह के पास इतना पैसा नहीं है। | This loan can't be given now, because the group doesn't have that much money. |

### Screen frame

Every group-phone screen uses the same frame, so a woman who has seen one meeting knows where everything is.

&#91;embedded content: turn screen · the frame every group-phone screen shares\]

The status strip, the big buttons and the bottom row stay fixed on every screen; only the middle changes from attendance to turns to the cash count.

### Accessibility and devices

- Works with TalkBack, with a label on every icon and text that scales to 200% without breaking.
- Runs on entry-level Android 9 or later; voice models download per language, so the first install stays small.
- Every voice step has a keypad fallback, today's "try without mic" path.

## Integrations

Every outside system sits behind one adapter in `integrations/`, with a fake version for tests. A failing outside system never stops a meeting: the work waits in the queue and retries, and every adapter logs what left, when, and under which consent.

| System | What flows | How | What to arrange |
| --- | --- | --- | --- |
| LokOS | Profiles, meetings, member and group transactions, LokOS codes | LokOS-layout workbooks now; the API adapter once access is granted | Data dictionary, API specification and a test environment from the state mission or Digital India Corporation |
| Banks | Passbook entries, statements, loan papers | Passbook photos and statement uploads now; the bank linkage pack as a PDF; Account Aggregator data later | A regulated partner registered to receive Account Aggregator data |
| UPI | Members paying savings or instalments into the SHG account | A UPI link or QR for the SHG account, matched from the statement; UPI 123PAY for feature phones | The SHG account's UPI address from its bank; Lekha Sakhi never holds money |
| Aadhaar | A yes-or-no identity check for members without smartphones | Face authentication or a registered fingerprint scanner, through an approved authentication agency | Approval under the 2025 rules and a partner agreement |
| Schemes | Rules, deadlines, forms and where to apply | Dated rule files from official pages; myScheme links; hand-offs to the bank, post office or a common service centre | A reviewer for every rules change |
| WhatsApp | Receipts, reminders, voice notes | WhatsApp Business Platform through a business solution provider | Approved templates and recorded opt-in |
| SMS | Reminders without amounts | A DLT-registered sender | Entity, headers and templates registered on DLT |
| Voice line | Balance by call and missed-call callback | A telephony provider with Indian numbers | A toll-free or local number and IVR flows per language |
| Push | "Something to approve" and reminders | Firebase Cloud Messaging, with no names or amounts in the message | A Firebase project |
| Speech | Audio in, text out; text in, audio out | sherpa-onnx on the phone, IndicConformer on our servers, Sarvam and Bhashini as hosted back-ups | API keys and spending limits |
| Wispr Flow | Dictated meeting discussion and notes | Wispr Flow's API, behind the speech adapter, never for amounts | API access and its data terms |
| Language model | Notes drafts and messy sentences | Gemini behind an adapter | Terms that keep no data |
| Digital Aajeevika Register | Members' livelihood income | Export from `livelihoods`, with consent | Its format, from the LokOS data dictionary |

## Quality

Each module is done only when its tests pass and its acceptance check holds. The checks are written so a coding agent can run them, except the field checks, which need real groups.

| Module | Tests | Done when |
| --- | --- | --- |
| core | Money, ids, canonical JSON | The phone and the server produce identical bytes and hashes for the same object |
| identity | Passkeys against a virtual authenticator; replays, wrong hashes, missing fingerprint check | A proposal cannot pass with too few signers, with the requester signing, or with one woman signing twice |
| registry | LokOS field rules, profile versions, cut-off import | An imported cut-off sheet reads back with the same totals |
| meetings | Every state machine, plus a full meeting through the API | Nothing posts before "haan", and a 20-member meeting finishes within 30 minutes in a field trial |
| voice | A fixture corpus per language: numbers, fractions, names, intents, noisy audio | Accuracy on the corpus meets the agreed bar, and read-back starts within 1.5 seconds |
| ledger | Property tests: every entry balances, a reversal restores balances, rebuilding from postings matches stored positions, statements tie | Changing any single stored byte makes "Hisaab jaanchiye" fail at that entry |
| loans | Flat and declining schedules, moratoriums, repayment order | Every schedule sums to principal plus interest, to the rupee |
| approvals | The rules table, expiry, pause and resume | An approved proposal executes exactly once, even when retried |
| bank | Passbook photo samples, reconciliation cases | Matched rows equal the statement, and unmatched rows become tasks |
| planner | Each dated rules file; worked examples | A 12-member group with ₹40,000 saved is told it needs ₹10,000 more, ₹834 each, for a ₹3 lakh first loan |
| sync | Two phones offline, duplicate batches, wrong clocks | Phone and server balances match after sync, with no double entries |
| integrations | Saved sample LokOS files | Every export matches its sample's layout and the group's totals |
| reports | Each PDF in each script | Numbers match the ledger, and no text is cut or garbled |
| security | OWASP MASVS checks, dependency and secret scans in CI, an outside penetration test | No open high-severity findings |
| accessibility | TalkBack, 200% text, contrast | Every action is reachable by voice, by touch and with TalkBack |
| field | Usability sessions with real SHGs | Members finish a turn, a loan request and a balance check without help |

**Release gates.** Every test passes, migrations run forward and back, scans are clean, the Android build stays within its size budget, and the last field test is signed off by the CRP who ran it.

## Build order

The order follows dependencies, not dates. Each stage is named for what it makes possible; hand it to agents module by module, with the module's function table as the spec and its Quality row as the acceptance test.

| Stage | What gets built | Needs | Done when |
| --- | --- | --- | --- |
| Foundation | `core`, PostgreSQL with migrations and row-level security, ULIDs, the vault, sign-in skeleton, CI with scans | Nothing | Today's tests pass on the new base |
| Trustworthy books and approvals | `identity` passkeys and roles, `approvals`, the double-entry `ledger` with chain and seals; today's meeting flow moved onto them with the opening quorum, cash count and seal; `apply_action` removed | Foundation | A full meeting runs online with three fingerprints, and "Hisaab jaanchiye" passes |
| Loans | `loans`, with requests and appraisal in the meeting, group borrowings and cash credit | Books and approvals | A loan goes from request to closure only through approved proposals |
| Offline Android app | Capacitor shell, encrypted event log, `sync`, on-device voice, QR approvals | Books and approvals | A meeting held in airplane mode syncs later with no double entries |
| Bank and LokOS | `bank`, reconciliation, passbook scans, cut-off import, LokOS exports and the mapping file | Books and approvals; the LokOS-shaped `registry` | A real group's cut-off sheet goes in and its LokOS workbook comes out with matching totals |
| Member self-service | Her own phone screens, `notify`, the voice line | Offline app | A member checks her balance by app, WhatsApp and phone call |
| Planner and livelihoods | `planner` with dated scheme rules, goals and the SIP explainer; `livelihoods` | Member self-service | Every planner figure matches a hand calculation and every scheme rule has a reviewed source |
| Federation and reports | VO and CLF consoles, CIF lending, alerts, all PDFs, the audit pack | Books and approvals; LokOS exports | A VO sees sealed meetings from its SHGs and lends CIF through its own quorum |
| More languages and polish | Language packs beyond Hindi, the full design system, lessons, practice mode | Can run beside every stage after the offline app | Each new language passes its own voice corpus |
| Hardening and pilot | Penetration test, OWASP MASVS review, DLT and WhatsApp registrations, field trials with real SHGs | Everything above | The release gates in Quality are met |

## Sources

Checked on 7 December 2026.

**Your material**

- [LekhaSakhi repository](https://github.com/Prathamalekar/LekhaSakhi)
- [Lekha Sakhi: finale plan — research, system design and workflows](https://claude.ai/artifact/LCuwpnraMX6ia6KNuEGzo6)
- [Bolti Bahi: Round 2 architecture and build guide](https://claude.ai/artifact/4ZWSxoM3h4t11zcBXsXrhE)
- [Bolti Bahi: meeting notes with Gemini](https://claude.ai/artifact/Vfg7Ax1ZqaFKbuxieSsxoM)

**LokOS and NRLM**

- [Digital India Corporation: LokOS](https://dic.gov.in/projects/lokos-lok-people-os-operating-system/)
- [LokOS SHG Transaction manual, v2.3.5](https://cdn.lokos.in/lokos-in/documents/SHGTransactionV2.3.5.pdf)
- [LokOS web manual: CBO profile approval](https://cdn.lokos.in/lokos-in/documents/2.Web%20User%20Manual%20Module%202-CBO%20Profile%20Approval%20%281%29.pdf)
- [Telangana LokOS dashboard](https://lokos.telangana.gov.in/)
- [NRLM MIS field notes](https://www.scribd.com/document/812084239/Notes-3)
- [Uttarakhand SRLM cut-off transaction sheet](https://uksrlm.uk.gov.in/wp-content/uploads/2019/09/Cut-off-Trans-Sheet-Final.pdf)
- [RBI master circular on DAY-NRLM](https://www.rbi.org.in/Scripts/BS_ViewMasterCirculars.aspx?Id=12665)
- [Digital India Corporation: Lakhpati Didi](https://dic.gov.in/initiative_social/lakhpati-didi/)
- [PIB background note on Lakhpati Didi and the Digital Aajeevika Register](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/aug/doc2024829382701.pdf)
- [PIB backgrounder on LokOS, July 2026](https://pib.gov.in/PressReleasePage.aspx?PRID=2280986)

**Regulators and rules**

- [PIB: DPDP Rules notified](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf)
- [UIDAI: Aadhaar Good Governance portal](https://uidai.gov.in/images/AadhaarGoodGovernancePortal.pdf)
- [RBI: Authentication mechanisms for digital payment transactions](https://rbi.org.in/SCRIPTS/BS_ViewMasDirections.aspx?id=12898)
- [RBI: FREE-AI committee report](https://rbi.org.in/scripts/PublicationReportDetails.aspx?ID=1306)
- [SEBI: Investment Advisers (Second Amendment) Regulations, 2024](https://www.sebi.gov.in/legal/regulations/dec-2024/securities-and-exchange-board-of-india-investment-advisers-second-amendment-regulations-2024_89980.html)
- [Khaitan & Co: summary of the CERT-In directions of 28 April 2022](https://khaitanco.com/sites/default/files/2022-04/Ergo_30042022.pdf)
- [TRAI: advice to senders on DLT registration](https://trai.gov.in/advice-to-senders)
- [NPCI: UPI 123PAY](https://npci.org.in/what-we-do/upi-123pay/product-overview)

**Tools**

- [Android: Credential Manager with WebView](https://developer.android.com/identity/sign-in/credential-manager-webview) and [passkey architecture](https://developer.android.com/identity/passkeys/architecture)
- [Capacitor](https://capacitorjs.com/) and [@capacitor-community/sqlite](https://github.com/capacitor-community/sqlite)
- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)
- [AI4Bharat IndicConformer](https://github.com/AI4Bharat/IndicConformerASR) and [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts)
- [Wispr Flow API documentation](https://api-docs.wisprflow.ai/)
- [procrastinate](https://procrastinate.readthedocs.io/) and [py\_webauthn](https://github.com/duo-labs/py_webauthn)
- [OpenBao](https://openbao.org/) and [OpenTofu](https://opentofu.org/)
- [OWASP MASVS](https://github.com/OWASP/masvs)
