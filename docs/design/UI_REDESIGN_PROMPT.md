# Lekha Sakhi: redesign the app's look (frontend only)

Give this whole file to the agent, with the reference image `docs/design/reference.png`.

---

## 0. The rules that outrank everything below

You are restyling a working app. You are not rebuilding it. Read this section twice.

1. **Frontend only.** Change files under `frontend/src/`, `frontend/index.html` and `frontend/public/`.
   Never change anything under `backend/`, `frontend/android/`, `deploy/`, `docker-compose.yml`, `.env*`
   or `docs/` (except your own report, section 13).
2. **The API stays exactly as it is.** Do not touch `frontend/src/api/` (including `openapi.json`
   and `schema.d.ts`). Do not add, rename or remove a server call. Do not invent an endpoint. Do not
   change what any request sends or what a screen does with an answer.
3. **Logic stays exactly as it is.** These folders hold behaviour, not looks. Read them, never change
   them: `store/`, `offline/`, `native/`, `flow/`, `voice/` (parser, read-back, listeners, speakers,
   phrases) and `app/mode.ts`. You may change the JSX and styling in `screens/`, `components/`,
   `app/*App.tsx` and `index.css`. You may also move a component's markup around. Keep every prop,
   callback, hook call and the order things happen in.
   If a screen needs data that no store function gives today, **do not fetch it**. Leave it out and
   list it in your report (section 13).
4. **No mock data.** Every number on screen comes from the store, as it does now. If there is no data,
   show the empty state. Never show a sample figure.
5. **No new npm packages.** Use what is installed: React 19, Tailwind CSS 4 (configured in
   `src/index.css` with `@theme`, no tailwind.config file) and `lucide-react` for icons. Draw charts
   as plain SVG. Fonts are files you add (section 3.2), not packages.
6. **The folders depend one way.** `src/architecture.test.ts` and ESLint enforce this. A screen imports only
   from `store`, `flow`, `components`, `voice`, `i18n` and `design`. Only `api/client.ts` calls `fetch`.
   Put the design tokens and shared design pieces in a new `src/design/` folder (already allowed).
7. **Tests stay green.** Run these after each phase and before you finish:
   `cd frontend && npx vitest run --maxWorkers=2 && npm run build && npx eslint src`.
   ESLint already reports 7 errors in older files (GroupApp, useMeetingFlow, useNotesFlow,
   NotesScreen, ui.tsx, client.test.ts). Do not add new ones.
   If a test checks visible text or markup you changed, update the test so it keeps checking the same
   behaviour. Never delete a test, and never weaken what it asserts.
8. **No git push, no commits** unless the person who gave you this file asks. Never open or print `.env`.

## 1. What Lekha Sakhi actually is (the reference image gets this partly wrong)

Lekha Sakhi is bookkeeping for **women's self-help groups (SHGs)** in India, voice first. It is
not a personal expense tracker. The reference image shows a personal income and expense app.
**Take its look; do not take its product model.**

Read before you start: `CLAUDE.md` (the six rules and the module table) and `docs/PRODUCT_SPEC.md`
sections "Function map, app" and "Her own phone screens".

### The app has three modes, chosen by `app/mode.ts`; each needs the new look

| Mode | Who | Code | Screens today |
| --- | --- | --- | --- |
| Her own phone | A member, or an office bearer on her own phone | `app/MeApp.tsx`, `screens/me/` | Khata (her savings and loan), Loan, LoanAsk, Goals, Schemes, Income (her diary), Approvals, ScanToApprove, Privacy, Settings, Federation |
| Group phone | The group's shared phone during a meeting | `app/GroupApp.tsx`, `screens/meeting/` | Home, Quorum, Attendance, Agenda, Turn, Requests, GroupMoney, Summary (with the cash count), Seal, Notes, Attention, MemberGrid |
| Console | Office bearers and the bookkeeper, in a browser | `screens/console/` | Ledger, Members, OfficeBearers, Settings, Setup |

Plus `screens/shared/` (SignIn, Enrol). Every one of these gets the new look, not just Home.

### Rules from the product that the redesign must keep

- **Nothing is saved until she says "haan".** The app reads every amount back aloud in her language,
  then waits for "haan" (yes) or a tap on the confirm button. Keep the read-back before the confirm
  step everywhere (`HaanCard`, the turn screen, the Sakhi drafts). The confirm button must not be
  usable while the read-back is still being spoken, if it is like that today.
- **There is no "delete" for money.** The books are append-only and hash-chained. Before "haan" she
  can change or cancel freely. After "haan", a correction is a *proposal* that office bearers sign.
  So the reference's "Edit" and "Delete with confirmation" on a saved entry become:
  - "Galat hai? Sudhaar maangiye" (ask for a correction), which leads to the proposal flow where it
    exists today, or to a disabled "Jald" button (section 9) where it does not;
  - for her income diary, only what the diary's store functions already allow.
- **The AI proposes; the women decide.** Sakhi (Gemini online, the phone's own model offline) can open
  screens and draft things. It never saves money. Do not add any button that saves without "haan".
- **Her balance is private.** Show a member's own savings and loan only on her own phone. Do not add
  member balances to the group phone or the console where they are not shown today.
- **Money is whole rupees.** Display amounts with the existing `formatRupees` (₹1,25,000, Indian
  grouping). Never compute or round money in a component.
- **No claims the app cannot prove.** No "100% secure", "bank-grade encryption" or "Trusted & Secure"
  badges, unlike the reference. The trust comes from what she can see: the read-back, the signatures,
  the seal, "Hisaab jaanchiye" (the books check).
- **Offline first.** The phone works with no internet. Show the sync state of what she recorded where the
  store exposes it today: saved on this phone, waiting to send, sent, or failed. Never say "saved"
  for something that was not.

### How the reference screens map to real screens

| Reference | Real screen | Notes |
| --- | --- | --- |
| Home (dashboard) | Her phone: **Khata** | Her savings by type, her loan, the next amount due. Not "net recorded activity". |
| Voice: listening | Sakhi's panel, the turn screen, LoanAsk, the Income diary | One shared look for all listening |
| Voice: confirmation | `HaanCard`, the turn's read-back, Sakhi drafts | "Maine suna" (what I heard), then the amounts, then Haan / Badliye / Radd |
| Hisaab (transactions) | Her phone: her entries (Khata, Loan schedule, Income diary). Console: **Ledger** | Filters only if the screen already has the data for them |
| Reports | Her passbook PDF and summary (`store/reports.ts`), Income summary, Goals progress. Console: minutes and year-end PDFs | Every figure from the store, with its period stated |
| More | Settings (Bhasha aur awaaz), Privacy, Schemes, Approvals, Federation, Help | |
| "Aaj 1200 rupaye sabzi bechkar mile" | Her **Income diary** (`screens/me/Income.tsx`) | This is the one place the reference's income and expense model fits |

## 2. The centre mic: one button, always in the middle of the bottom bar

This is the single most important layout decision.

- **Every screen in every mode** shows one large round mic button, **centred** in a fixed bottom bar
  that never moves or scrolls away. Size 64–72 px, primary teal (`--color-primary`), white mic
  icon. It sits raised about 12–16 px above the bar, with a 4 px ivory ring so it reads as one
  piece with the bar. Under it is a label: "Sakhi" by default, or the screen's own label.
- **The behaviour already exists. Do not write a new one.**
  - `components/PhoneFrame.tsx` already has a fixed bottom row (mic, help, back) and an `onMic`
    prop. By default the mic opens Sakhi listening through `voice/sakhiBus`, and a screen may pass
    its own `onMic`.
  - `components/SakhiButton.tsx` is mounted once in `app/App.tsx` on every screen. It is Sakhi:
    Gemini online, the phone's own model offline, and "… kholo" opens a screen.
  - Restyle and position these so that **exactly one mic is visible, at the bottom centre**, on
    every screen. Keep both behaviours:
    - a screen's own `onMic`, when it passes one;
    - otherwise, opening Sakhi listening.
  - If SakhiButton draws a floating button of its own, merge it into the centre slot. Do not show
    two mics.
- **Screens with a task mic.** The turn screen and others have a big mic that is part of the task
  (`MicButton`, the "Bolkar entry karein" card).
  - Keep that big card in the content, styled as in the reference.
  - The centre mic stays Sakhi.
  - The two never listen at once. The app's rule is "listen or speak, never both", so while one is
    listening the other is shown disabled.
- **States of the centre mic:**
  - idle: teal;
  - listening: turmeric ring that pulses, with a waveform;
  - thinking: a spinner inside;
  - speaking: a speaker icon;
  - offline: a small "offline" dot. It still works, because the phone's own model answers.
  - Map these to the existing `Status` values in `SakhiButton` and `flow/states.ts`. Do not add states.
- **The bottom bar on her own phone:** Home · Hisaab · **[Mic]** · Reports · More, each with an icon
  *and* a text label. The selected tab is primary teal with a sage pill behind the icon.
- **The bottom bar on the group phone:**
  - Outside a meeting: Home · Members · **[Mic]** · Ledger · Settings (the existing `GROUP_PLACES`).
  - During a meeting, the side tabs go away. The bar keeps the mic in the centre, with Back on the
    left and the screen's next step on the right. The meeting's progress stays at the top
    (`StepTracker`).
- **The console:**
  - On a wide screen, a left sidebar for navigation, with the mic centred at the bottom of the
    content area.
  - Under 768 px wide, the same bottom bar as her phone.
- Help ("madad") stays reachable on every screen. `PhoneFrame` has a `help` line that is spoken. Put
  its button in the header's top right corner (a `CircleHelp` icon with the label "Madad"), because
  the centre now belongs to the mic.
- Navigation must still go through the existing places (`app/places.ts`, `flow/route.ts`), so voice
  and taps reach the same screens.

## 3. Design system

### 3.1 Colours (contrast checked)

Put these in `src/index.css`'s `@theme` as CSS variables (Tailwind 4 turns `--color-*` into
classes). Use them everywhere. No hex values in components.

| Token | Hex | Use | Contrast |
| --- | --- | --- | --- |
| `--color-primary` | #176B63 | Main buttons, the mic, the selected tab | White on it: 6.3:1 |
| `--color-primary-deep` | #124F4A | Pressed state, headers | White on it: 9.4:1 |
| `--color-ivory` | #F7F8F4 | Page background (~45%) | |
| `--color-surface` | #FFFFFF | Cards (~25%) | |
| `--color-sage` | #DCEBE5 | Soft surfaces, selected pills (~10%) | Teal on it: 5.1:1 |
| `--color-turmeric` | #E9A23B | Voice highlights, reminders, "Jald" pills (~5%) | **Dark text only** (6.4:1). White on it fails (2.2:1) |
| `--color-ink` | #1E302C | Main text | 13:1 on ivory |
| `--color-ink-soft` | #5F6B66 | Secondary text | 5.2:1 on ivory. The reference's #687570 is only 4.5:1 on ivory and 3.9:1 on sage, so darken it |
| `--color-line` | #E4E9E5 | Borders and dividers only, never text | |
| `--color-in` | #2E7D5B | Money coming in (savings, income) | 5.0:1 on white |
| `--color-out` | #B84A4A | Money going out, errors, overdue | 5.1:1 on white |

- Green and red never carry meaning alone. Always add a word ("Jama", "Kharcha", "Baaki") and a
  sign or arrow.
- No gradients on surfaces, no neon colours, no dark theme. The current `body` radial gradients in
  `index.css` go.
- Today's emerald and stone Tailwind classes are replaced by the tokens.

### 3.2 Type

- **Noto Sans** and **Noto Sans Devanagari**, served from the app itself:
  - Add `.woff2` files (regular, semibold and bold; subset to Latin and Devanagari) under
    `frontend/public/fonts/`, together with their OFL licence file. Declare them with `@font-face`
    and `font-display: swap`.
  - **No Google Fonts link or any font CDN.** The app must work offline, and the page must not call
    outside servers.
- Replace `"Inter"` in `--font-sans` with Noto Sans. Keep the Devanagari stack for `[lang="hi"]` and
  `[lang="mr"]`.
- **Sizes in rem, never px.** The text-size setting (`voice/preferences.applyTextSize`) scales the root
  font size: rem lets every text grow with it.

| Role | Size | Weight |
| --- | --- | --- |
| Screen title | 1.5–1.75rem | 600 |
| Card title | 1.125–1.25rem | 600 |
| Body | 1–1.125rem (never below 1rem; today's minimum is 18 px) | 400 |
| Helper | 0.875–0.9375rem, only for secondary information | 400 |
| Amount | 1.625–2rem, `font-variant-numeric: tabular-nums` | 700 |

### 3.3 Space, shape and motion

- 8 px grid. Screen padding 20–24 px.
- Touch targets at least 48×48 px; the existing frame uses 56 px, so keep 56 where it is.
- Main buttons are 52–56 px tall.
- Card radius 16–20 px, input radius 12–14 px.
- One soft shadow token for cards, and one stronger shadow for the mic.
- Motion:
  - 150–250 ms, ease-out;
  - reuse the existing `fade-up`, `pop` and `ring` keyframes or replace them in `index.css`;
  - wrap every animation in `@media (prefers-reduced-motion: no-preference)`;
  - the waveform becomes a calm static bar when reduced motion is on.

### 3.4 Components

- Put tokens in `src/design/tokens.ts` (and the CSS variables), shared primitives in
  `components/ui.tsx`, and new pieces in `components/`.
- Restyle the existing components first: `PhoneFrame`, `AppShell`, `MicButton`, `SakhiButton`,
  `AmountCard`, `HaanCard` (in `screens/me`), `StatusBanner`, `SpokenLine`, `StepTracker`,
  `MemberTile`, `Keypad`, `NoteCounter`, `SignPanel`, `QrApprovalPanel`, `BooksCheckCard`,
  `Journal`, `ProposalsPanel` and `RecordingBanner`.
- Add only what is missing:
  - `BottomBar` (with the centre mic slot);
  - `SummaryCard`, `EntryRow` (icon, words, date, amount with sign and label);
  - `FilterChips`, `SearchField`;
  - `EmptyState`, `LoadingState`, `ErrorState` (each with a spoken line through `say()`, where a
    phrase exists);
  - `SyncBadge`;
  - `ConfirmDialog` (for leaving with unsaved words, never for deleting money);
  - `FutureAction` (section 9);
  - `Waveform` and `BarChart` (SVG).

## 4. Speech and words

- **Spoken lines come only from phrase files** through `say(key)` (`voice/readback.ts`).
  - Do not hard-code text to be spoken.
  - Do not edit `frontend/src/voice/lang/*`: those files are generated from the server.
  - If the new design needs a spoken line that has no phrase, show the text but do not speak it, and
    list the key and wording you want in your report. The backend team will add it.
- **Visible labels** stay in simple Roman Hindi, as the app does today ("Mera khata", "Bhasha aur
  awaaz"). A `Line` from `say()` has `show` for the screen and `speak` for the voice; keep using
  both.
- Use everyday words, not accounting terms: "Jama" (paid in), "Baaki" (left to pay), "Bachat"
  (savings), "Kisht" (instalment). No "debit" or "credit" outside the console's Ledger.
- Every icon has a text label under or beside it. Never an icon alone.
- Her language is Hindi or Marathi. Marathi shows as "मराठी (jald)" until its phrases exist. Lay out
  every screen so that longer Marathi words wrap rather than clip.

## 5. Screens

Do each one fully: normal, empty, loading, error and offline.

**Her phone**
- **Home (Khata):**
  - Greeting with her name and photo or avatar.
  - A summary card: her savings by type, her loan left, the next instalment and date, from `store/me`.
  - Tapping a number speaks it to her (it does today; keep that).
  - A "Bolkar puchhiye" card inviting her to use the centre mic.
  - Her recent entries, then the existing buttons (Loan maangiye, Goals, Schemes, …) as a tidy grid.
- **Hisaab:** her entries from what the store gives today (savings and repayments, loan schedule,
  diary), with Aaj / Is hafte / Is mahine / Sab filters applied on the phone to data already loaded.
  Each row opens a detail sheet: what, when, how much, who recorded it, and its sync state.
- **Reports:**
  - Her passbook summary, with the passbook PDF download (`store/reports.passbookPdf`).
  - Her income summary from the diary, and her goals' progress.
  - One simple SVG bar chart per period, with the period written above it.
  - A one-line explanation only if it comes from a phrase or is a plain fact computed from the
    shown figures, for example "Is mahine jama ₹1,200". No advice.
- **More:**
  - A profile row.
  - Bhasha aur awaaz (language, speed, text size, voice, offline packs), Privacy, Schemes.
  - Approvals, for office bearers only.
  - Gram sangathan, for VO people only.
  - Madad, then the future entries (section 9), then Sign out if it exists today.
- **Voice everywhere:** follow section 6.

**Group phone**
- **Home:** the next meeting, the last seal, one big "Meeting shuru kariye" button.
- **Quorum:** three rings that fill as each office bearer signs, plus the QR path.
- **Attendance:** big photo tiles.
- **Turn:** her photo, her dues spoken, the task mic, the read-back, Haan.
- **Requests, Group money, Summary and cash count** (the note counter totals itself), **Seal:**
  a stamp moment with the three fingerprints.
- **Notes.**
- Large type, readable from arm's length on a table.

**Console**
- Ledger, Members, Office bearers, Settings, Setup: the same tokens, as dense tables on a wide
  screen and cards on a phone.

**Shared**
- SignIn and Enrol: one task per screen, big steps, and the reason for each permission in plain
  words.

## 6. Voice states (style the ones that exist; do not invent new ones)

The voice machines live in `flow/` (`flow/states.ts`: `Mode` = ask, confirm_guess, readback,
which_field, correct_amount, keypad, done; `Status` = speaking, listening, thinking, waiting,
finished) and in `SakhiButton`. Give each one a clear look:

| State | Look |
| --- | --- |
| Idle / waiting | Mic teal, one line saying what to say ("Boliye: kitna jama kiya") |
| Speaking (the app talks) | Speaker icon, the spoken line shown large, mic disabled |
| Listening | Turmeric ring pulse, waveform, "Sun rahi hoon…", a Stop button |
| Thinking | A spinner with "Samajh rahi hoon…"; never a frozen screen |
| Read-back | "Maine suna:" with her words, then each amount on its own large line, then Haan (primary) / Badliye (secondary) / Radd (text button) |
| Which field / correct amount | Only the field being fixed is highlighted |
| Keypad (too noisy or after tries) | The existing `Keypad`, restyled, with "Mic se phir boliye" to go back |
| Done / saved | A check mark, "Jud gaya" and the saved amount; the sync badge if offline |
| Not understood / failed / no mic permission / no network | Each has its own message, with the next step as a button. Her unsaved words stay on screen |

If a state in the brief you were given has no equivalent in the code, do not build it; list it in
your report.

## 7. Trust, shown on screen

- Always show what was heard, and the amounts extracted, before the confirm step.
- After a save, say and show exactly what was saved.
- The sync badge on anything recorded offline.
- The "Hisaab jaanchiye" card (`BooksCheckCard`) shows the books check: green when the chain and seals
  check out, red with the reason when not.
- Signatures show whose fingerprint was given, as rings or ticks with names.
- The Privacy screen is reachable in two taps from Home.

## 8. Accessibility

- Test the layout at 360×640 (a small Android phone) and at the "Aur bada" text size. Nothing may clip
  or overlap. The bottom bar must not cover content; add bottom padding equal to its height.
- Every button has an accessible name; the mic's changes with its state ("Sakhi se boliye", "Sun
  rahi hai, rokne ke liye dabaiye").
- Focus is visible, with a 2 px teal outline and an offset.
- Set `lang="hi"` or `lang="mr"` on Devanagari text so screen readers and fonts pick it up.
- Amounts are announced in words. The `speak` side of a `Line` already holds them; use it as the
  `aria-label`.

## 9. Buttons for features coming later (design them now, keep them honest)

The server has more than the screens show, and more is planned. Add these as **`FutureAction`**
buttons so the layout already has their place.

How `FutureAction` looks and behaves:
- The same size and shape as a real button, with a sage background, `--color-ink-soft` text, and a
  small turmeric "Jald" pill with dark text.
- `disabled` and `aria-disabled`. Tapping it does nothing and saves nothing.
- Keep the list in one file, `src/design/futureActions.ts` (id, label, icon, where it goes). When a
  feature ships, it becomes a real button there.
- **Before** marking an item "Jald", check whether a store function and a screen already do it. If one
  does, wire the real button to it (UI only), and say so in your report. Never call an endpoint the
  store does not already call.

| Where | Label | Icon (lucide) | What it will do |
| --- | --- | --- | --- |
| Her Home / Loan | UPI se bhariye | `IndianRupee` | Pay an instalment by UPI (Razorpay later). Note: `store/me.payByUpi` exists; check if a screen uses it |
| Her Home | Phone par suniye | `PhoneCall` | Hear her balance on a phone call (server ready, deferred by the owner) |
| Her entry detail | Galat hai? Sudhaar maangiye | `Flag` | Raise a dispute or correction, settled in a meeting |
| More | Sandesh | `MessageSquare` | Her WhatsApp receipts and reminders |
| More | Seekhiye | `GraduationCap` | Short spoken lessons (interest, the seal, approvals) |
| More | Naya kya hai | `Sparkles` | What changed in this update, spoken once |
| Group phone Home | Abhyaas meeting | `PlayCircle` | A practice meeting that saves nothing |
| Group phone Home | Receipt bhejiye | `Send` | Send members' receipts after a meeting |
| Console | Passbook scan | `ScanLine` | Photograph a bank passbook; each row is read back |
| Console | Bank milan | `Scale` | Bank reconciliation |
| Console | Statement daaliye | `FileUp` | Import a bank statement (CSV) |
| Console | Cut-off sheet | `FileSpreadsheet` | Import a group's existing books |
| Console | LokOS file | `Download` | Download the LokOS workbooks |
| Console | Reports | `FileText` | Meeting minutes and year-end PDFs (`store/reports.ts` has these; check if a screen uses them) |
| Console | Samooh profile | `Building2` | Group profile, bylaws, bank accounts |
| Gram sangathan | VO ko bhejiye | `Forward` | Escalate a dispute to the VO |
| Settings | मराठी | `Languages` | Marathi (already shown as "(jald)"; keep that logic) |

## 10. Phases (do them in order; tests green after each)

1. **Audit.** Read the files named here and write down, for your report:
   - each mode's screens, their navigation and which store functions each calls;
   - where the mic and Sakhi live;
   - every voice state.
   Change nothing yet.
2. **Tokens, fonts and base components:** `index.css`, `src/design/`, `components/ui.tsx`,
   `PhoneFrame`, `BottomBar` with the centre mic.
3. **Her phone:** Home, Hisaab, Reports, More, then every other `screens/me` screen.
4. **Voice:** every state in section 6, in Sakhi's panel, on the turn screen, in LoanAsk and in the
   diary.
5. **Group phone:** every meeting screen.
6. **Console and shared screens.**
7. **Empty, loading, error, offline and permission states** everywhere; `FutureAction` buttons.
8. **Check and polish:** section 11.

## 11. Check before you call it done

Run all of these: `npx vitest run --maxWorkers=2`, `npm run build`, `npx eslint src` (no new errors),
and `src/architecture.test.ts` green.

Then run the app (`npm run dev`; the local server and dev sign-in are described in `CLAUDE.md`) and
walk these journeys at 360×640, at normal and "Aur bada" text size:

1. Sign in → her Home → tap a number and hear it → centre mic → "mera loan dikhao" → the Loan
   screen opens.
2. Income diary: speak "aaj 1200 sabzi bechkar mile" → read-back → Badliye (fix the amount) → Haan →
   the entry is in Hisaab and Reports.
3. Loan maangiye → read-back → Haan.
4. The same with the network off: the mic still opens screens offline, entries show "waiting to
   send", nothing says "saved" falsely.
5. Microphone permission denied: a clear message, and the keypad path still works.
6. Group phone: start a meeting → quorum → attendance → one turn with a read-back and Haan → cash count
   → seal.
7. Settings: change the text size and speed, try Marathi ("(jald)"), and restart the app: the
   choices are kept.
8. Every screen: exactly one mic, at the bottom centre; no two mics listening; nothing hidden under the
   bottom bar.

Ask the person who gave you this file to check the Android build on a phone
(`npm run android:sync`, then the Gradle build in `CLAUDE.md`); do not change `frontend/android/`.

## 12. Do not

- Change the backend, the API client, the contract, the store, the flows, the parser, the phrases or
  the Android project.
- Add npm packages, fonts from a CDN, analytics or any outside call.
- Show sample numbers, "secure" badges, or a balance that is not hers.
- Add delete for anything that holds money.
- Let anything save without the read-back and "haan".
- Add a second mic, or move the mic out of the bottom centre.
- Turn off a lint rule, add `eslint-disable` to hide a real problem, or skip a test.

## 13. Your report (write it to `docs/design/UI_REDESIGN_REPORT.md`)

1. The audit (phase 1).
2. Design tokens and components: new, changed, removed.
3. Screen by screen: what changed.
4. Accessibility changes.
5. Test results (paste the summary lines) and the journeys you walked.
6. **What the design wanted but the code cannot do yet.** For each item:
   - missing data or store functions;
   - missing spoken phrases (key and wording);
   - voice states that do not exist;
   - which future buttons stayed "Jald", and which you found already wired.
7. Known limits.
