# Lekha Sakhi UI Redesign Report

## 1. Audit (Phase 1)

### Modes, navigation, and store functions

| Mode (`app/mode.ts`) | Entry | Navigation | Screens & store calls |
| --- | --- | --- | --- |
| **Her own phone** (`me`) | `app/MeApp.tsx` | Fixed bottom bar (`Home` · `Hisaab` · `[Sakhi Mic]` · `Reports` · `More`) via `components/meNav.ts` + voice routing through `app/places.ts` (`ME_PLACES`) & `voice/sakhiBus.ts` | `Khata` (`store/me.{khata,loans,sayBalance,callMe}`, `store/livelihoods.income`, `store/approvals.mine`, `store/reports.{passbook,passbookPdf,keepFile}`), `Hisaab` (`store/livelihoods.income`, `store/me.{loans,khata}`), `Reports` (`store/reports.{passbook,passbookPdf,keepFile}`, `store/livelihoods.income`, `store/planner.goals`), `More` (`store/offlineApproval.canScanQr`), `Loan` (`store/me.{loans,khata}`), `LoanAsk` (`store/me.{askForLoan,answerLoan}`), `Goals` (`store/planner.{goals,draftGoal,answerGoal}`), `Schemes` (`store/planner.{mySchemes,recordEnrolment}`), `Income` (`store/livelihoods.{income,logIncome,answerEntry,addActivity}`), `Approvals` (`store/approvals.{mine,consent,registerPasskey}`), `ScanToApprove` (`store/offlineApproval.{scanQr,readAskFrames,answerAsk}`), `Privacy` (`store/me.{myConsents,withdrawConsent}`), `Settings` (`store/language.{languages,chooseLanguage}`, `store/intentModel.*`, `store/speech.{listeningPack,downloadListeningPack}`), `Federation` (`store/federation.{dashboard,cifLoans,seals,approveCif,declineCif,collectCif,answerCifPayment}`) |
| **Group phone** (`meeting`) | `app/GroupApp.tsx` (`mode="meeting"`) | Outside meeting: `Home` · `[Sakhi Mic]` · `Settings` (`navFor('meeting')`). During meeting: side tabs removed; `Back` · `[Sakhi Mic]` · `Next` + `StepTracker` on turns | `Home` (`store/meeting.{group,meetings,startMeeting}`), `Quorum` (`store/approvals.{officeBearers,proposal}`, `store/meeting.{meeting,openWithTwo}`), `Attendance` (`store/meeting.markPresent`), `Agenda` (`store/meeting.agenda`), `MemberGrid` (`store/meeting.{summary,needsAttention}`), `Turn` (`store/meeting.{startTurn,understand,recordTurn,confirmTurn,correctTurn}` via `useTurn`), `Requests` (`store/loans.{requests,newRequest,answer,appraise,decide,proposeDisbursement}`, `store/meeting.requestWithdrawal`), `GroupMoney` (`store/meeting.addGroupMoney`), `Summary` (`store/meeting.{understand,countCash,addUtterance}`), `Seal` (`store/meeting.{meeting,requestSeal}`), `NotesScreen` (`store/meeting.{notes,draftNotes,readback,approveSection,correctItem,approveNotes,exportNotes}`), `Attention` (`store/meeting.needsAttention`) |
| **Console** (`console`) | `app/GroupApp.tsx` (`mode="console"`) | `>= 768px`: fixed left sidebar (`Home`, `Sadasya`, `Ledger`, `Settings`) + centre mic centred at bottom of content area. `< 768px`: 5-slot bottom bar (`Home` · `Sadasya` · `[Sakhi Mic]` · `Ledger` · `Settings`) | `Setup` (`store/console/group.{saveGroup,reset}`), `Ledger` (`store/meeting.exportCsv`, `store/reports.{minutesPdf,annualAccountsPdf}`, `store/console/books.{check,journal,correction}`), `Members` (`store/console/group.{addMember,removeMember}`, `store/console/phones.{makeCode,codeForMember}`, `store/console/notify.{phoneOf,saveReceipts}`, `store/session.{me,consentNotice}`), `OfficeBearers` (`store/approvals.{officeBearers,setOfficeBearers,proposeOfficeBearers,registerPasskey}`), `Settings` (`store/session.config`, `store/console/group.{saveGroup,reset}`, `store/speech.{canInstallVoice,installHindiVoice}`) |
| **Shared** (`enrol`, `sign_in`) | `app/App.tsx` | `AppShell` with centred bottom bar (mic disabled before sign-in so no unauthenticated API calls are made) | `Enrol` (`store/session.{enrol,signIn}`, `store/device.APP_VERSION`), `SignIn` (retry callback) |

### Where the mic and Sakhi live

- `components/SakhiButton.tsx` is mounted once in `app/App.tsx` on `me`, `meeting`, and `console` modes and handles all Sakhi conversation logic (`store/sakhi.{ask,answerPending}`, `voice/sakhiBus.ts`, `voice/assistantStore.ts`).
- Previously, `SakhiButton` rendered a purple/fuchsia floating button on top of `PhoneFrame`'s own bottom-left mic button (creating two mics on screen).
- Now, `SakhiButton` renders **only** the Sakhi drawer when open; its live voice state (`idle` / `listening` / `thinking` / `speaking` / `offline` / `stop`) bridges through `src/design/sakhiUi.ts` to the single raised 68px centre mic in `components/BottomBar.tsx`.
- Task mics (`MicButton` on `Turn`, `Summary`, `NotesScreen`, plus local listeners in `HaanCard` and `LoanAsk`) never listen at the same time as the centre mic: `GroupApp` sets `assistantStore.micBusy`, and `HaanCard` / `LoanAsk` acquire `claimLocalMic()` while listening, disabling the centre mic.

### Voice states audited

- `flow/states.ts`:
  - `Mode`: `ask`, `confirm_guess`, `readback`, `which_field`, `correct_amount`, `keypad`, `done`
  - `Status`: `speaking`, `listening`, `thinking`, `waiting`, `finished`
- `components/SakhiButton.tsx`:
  - `Status`: `idle`, `listening`, `thinking`, `speaking` (+ offline routing via `store/sakhi` & `navigator.onLine`).

---

## 2. Design Tokens and Components

### Tokens & Fonts (`frontend/src/index.css`, `frontend/src/design/`, `frontend/public/fonts/`)

- **Self-hosted fonts** (no CDN/Google Fonts calls): `noto-sans-latin-{400,600,700}.woff2`, `noto-sans-devanagari-{400,600,700}.woff2`, and `OFL.txt` added under `frontend/public/fonts/` with `@font-face` (`font-display: swap`).
- **Colour tokens** in `@theme` (`index.css`) & `src/design/tokens.ts`:
  - `--color-primary` (`#176B63`), `--color-primary-deep` (`#124F4A`), `--color-ivory` (`#F7F8F4`), `--color-surface` (`#FFFFFF`), `--color-sage` (`#DCEBE5`), `--color-turmeric` (`#E9A23B`), `--color-turmeric-soft` (`#FDF3E1`), `--color-ink` (`#1E302C`), `--color-ink-soft` (`#5F6B66`), `--color-line` (`#E4E9E5`), `--color-in` (`#2E7D5B`), `--color-in-soft` (`#E8F4EE`), `--color-out` (`#B84A4A`), `--color-out-soft` (`#FAEBEB`).
  - Removed all body radial gradients, surface gradients, legacy Tailwind `emerald`/`stone`/`rose`/`sky`/`violet`/`fuchsia` classes, and hardcoded hex literals from components/screens.
  - All turmeric surfaces strictly use dark `--color-ink` text (6.4:1 contrast).
- **Motion & Focus**: All animations (`fade-up`, `pop`, `ring`, `wave-bar`) are wrapped in `@media (prefers-reduced-motion: no-preference)`. Global `:focus-visible` uses a `2px solid var(--color-primary)` outline with `2px` offset.
- **Rupee formatting**: `rupees()` in `src/design/tokens.ts` and `components/ui.tsx` delegates to `voice/readback.formatRupees()` (Indian grouping, whole rupees only, `tabular-nums`).

### New files

- `src/design/tokens.ts` — token map, typography role styles, `rupees()`, `inputClass`.
- `src/design/futureActions.ts` — single registry of all 14 honest "Jald" actions.
- `src/design/sakhiUi.ts` — pure in-memory store synchronizing Sakhi voice status and local mic claims with the centre mic.
- `src/design/design.test.ts` — unit tests for `rupees()`, `FUTURE_ACTIONS`, and `claimLocalMic()`.
- `src/components/meNav.ts` — React context for Her Phone's 4 primary tabs (`khata`, `hisaab`, `reports`, `more`).
- `src/components/BottomBar.tsx` — fixed bottom navigation with the single raised 68px centre mic (`CentreMicButton`) supporting 4-tab, 2-tab, meeting (`Back · [Mic] · Next`), and desktop sidebar-offset layouts.
- `src/components/Waveform.tsx` — voice activity waveform (static bar pattern under reduced motion).
- `src/components/BarChart.tsx` — plain SVG accessible bar chart with period badge, legend, and computed factual caption.
- `src/components/SyncBadge.tsx` — honest sync status pill (`saved_phone`, `waiting`, `sent`, `failed`, `stale`).
- `src/components/FutureAction.tsx` — disabled `aria-disabled="true"` tile/row button with turmeric "Jald" pill.
- `src/components/States.tsx` — `EmptyState`, `LoadingState`, and `ErrorState` (optional `say()` audio replay).
- `src/components/SummaryCard.tsx` — calm elevated summary card with tap-to-speak and paired directional metrics.
- `src/components/EntryRow.tsx` — transaction row with direction arrow, word label (`Jama`/`Kharch`/`Baaki`), and optional sync badge.
- `src/components/FilterChips.tsx` & `src/components/SearchField.tsx` — client-side filters and search input.
- `src/components/ConfirmDialog.tsx` — accessible modal confirmation (for non-money actions only; never for deleting money).

### Restyled existing components

- `PhoneFrame`, `AppShell`, `SakhiButton`, `ui.tsx`, `Avatar`, `MicButton`, `SpokenLine`, `AmountCard` (added `highlightField` prop for `correct_amount`), `StepTracker`, `Keypad` (added `onBackToMic`), `StatusBanner`, `TryWithoutMic`, `MemberTile` (added absent house icon), `NoteCard`, `NoteCounter`, `ProposalsPanel`, `QrApprovalPanel`, `QrFrames`, `RecordingBanner`, `SaveFile`, `SignPanel`, `BooksCheckCard`, `Journal` (responsive mobile cards + desktop table), `VoicePicker`.

### Removed elements

- Removed the duplicate floating purple Sakhi FAB in `SakhiButton.tsx` (merged into `BottomBar`'s centre mic).
- Removed the decorative radial gradients from `src/index.css` and multi-colour gradients from `AppShell`, `Home`, `Summary`, `Setup`, `Avatar`, `MicButton`, and `SakhiButton`.
- Replaced `window.confirm` in `Home.tsx`, `Members.tsx`, and `NotesScreen.tsx` with `ConfirmDialog`.

---

## 3. Screen-by-Screen Changes

### Her phone (`app/MeApp.tsx`, `screens/me/`)

- **Khata (Home)**: Greeting with `Avatar`, offline `SyncBadge`, tap-to-speak `SummaryCard` (savings by type + loan left + next instalment date/amount from `store/me`), solid teal `"Bolkar puchhiye"` card, recent diary entries preview, tidy 2-column action grid (preserving `Phone par suniye` / `callMe` and `Paasbook PDF`), and `FutureAction` for `UPI se bhariye`.
- **Hisaab (new tab)**: Combines loaded diary entries, loan schedule instalments, and savings positions with client-side `Aaj` / `Is hafte` / `Is mahine` / `Sab` filters and search. Tapping any row opens an accessible detail sheet with what, when, amount, recorder, `SyncBadge`, and `FutureAction` `"Galat hai? Sudhaar maangiye"` (no delete button).
- **Reports (new tab)**: Passbook summary card + `Passbook PDF dekhiye` download (`store/reports`), SVG `BarChart` for passbook & diary periods (`Is mahine` / `Haal ki entries`) with plain factual summaries (no advice), Lakhpati Didi progress bar, and Goals progress cards.
- **More (new tab)**: Profile card with role badges, grouped rows for `Bhasha aur awaaz`, `Meri jaankaari (Privacy)` (2 taps from Home), `Meri yojanaayein`, `Mere lakshya`, `Meri kamaai diary`, officer/VO items (`Manzoori`, `QR se manzoori`, `Samooh sambhaliye`, `Gram sangathan`), `Madad`, and honest `FutureAction` rows (`Sandesh`, `Seekhiye`, `Naya kya hai`).
- **HaanCard & LoanAsk**: Confirm button disabled while read-back is being spoken; local mic claim prevents simultaneous listening with the centre mic; `"Badliye"` edits before confirming without leaving orphaned drafts.
- **Loan, Goals, Schemes, Income, Approvals, ScanToApprove, Privacy, Settings, Federation**: Restyled completely with design tokens, `LoadingState`/`EmptyState`/`ErrorState`, `SyncBadge` offline indicators, `aria-label` in words on spoken numbers, and `FutureAction` (`upi_pay` on Loan, `entry_dispute` on Income detail, `vo_escalate` on Federation). Settings preserves existing `languages()` logic for Hindi and Marathi.

### Group phone (`app/GroupApp.tsx`, `screens/meeting/`)

- **Home**: Group totals, next/open meeting card with last seal badge, prominent `"Meeting shuru kariye"` button, past meetings with seal/notes actions, and `FutureAction` tiles (`Abhyaas meeting`, `Receipt bhejiye`).
- **Meeting flow** (`Quorum`, `Attendance`, `Agenda`, `MemberGrid`, `Turn`, `Requests`, `GroupMoney`, `Summary`, `Seal`, `NotesScreen`, `Attention`): Side tabs hidden during meetings in favour of `Back · [Centre Mic] · Next`; large arm's-length typography; `Turn` shows `StepTracker`, `SpokenLine`, `AmountCard` with highlighted correction field, `MicButton` with turmeric pulse + `Waveform`, `Keypad` with `"Mic se phir boliye"`, and clear `"Jud gaya"` completion card; `Seal` features the stamp moment, three fingerprint rings, offline QR panel, and `BooksCheckCard`.

### Console & Shared (`screens/console/`, `screens/shared/`)

- **Ledger**: Desktop dense tables (`>= 768px`), mobile cards (`< 768px`), wired CSV & PDF reports (`Baithak ka vivaran`, `Saal ka hisaab`), `BooksCheckCard`, responsive `Journal`, and honest `FutureAction` tiles (`Passbook scan`, `Bank milan`, `Statement daaliye`, `LokOS file`).
- **Members**: Two-column desktop layout, mobile cards, visible text labels on every icon action button (`Phone code`, `WhatsApp`, `Hataiye`), `ConfirmDialog` for member removal.
- **OfficeBearers, Settings, Setup**: Unified tokens, aligned multi-column form grids (`items-end`), `FutureAction` tiles (`Samooh profile`, `Cut-off sheet`) on Settings, calm factual trust copy on Setup.
- **Enrol & SignIn**: Step-by-step layout with plain Hindi explanation of device binding and permissions, retry UI on SignIn.

---

## 4. Accessibility Changes

- **Minimum touch targets**: Interactive controls use `min-h-12` (48px) to `min-h-14`/`min-h-16` (56–64px); centre mic is `68×68px`.
- **Rem-based sizing**: Typography uses `rem` throughout so `"Aam"` (100%), `"Bada"` (112.5%), and `"Aur bada"` (125%) scale every label, card, and button cleanly.
- **Labels on every icon**: Every tab, header action (`Madad`, `Wapas`, `Band`), and member row button (`Phone code`, `WhatsApp`, `Hataiye`) pairs its icon with visible text.
- **Screen-reader & language attributes**: Devanagari strings carry `lang="hi"` (or `lang="mr"` for Marathi); tappable rupee figures expose spoken `Line.speak` or `toWords()` as `aria-label`; centre mic updates `aria-label` by voice state (`"Sakhi se boliye"`, `"Sun rahi hai, rokne ke liye dabaiye"`, `"Samajh rahi hoon"`, `"Sakhi bol rahi hai"`).
- **Focus & reduced motion**: Global 2px teal `:focus-visible` ring with 2px offset; all animations gated behind `prefers-reduced-motion: no-preference`.
- **Bottom clearance**: `<main>` adds `pb-32` (`pb-48` when a floating primary action sits above `BottomBar`) so the fixed bottom bar never obscures content.

---

## 5. Test Results and Verification

### Automated Checks

```text
npx vitest run --maxWorkers=2
Test Files  35 passed | 1 skipped (36)
     Tests  246 passed | 2 skipped (248)
  ✓ src/architecture.test.ts (5 tests)
  ✓ src/design/design.test.ts (3 tests)

npm run build (tsc -b && vite build)
✓ 2345 modules transformed.
✓ built in 250ms

npx eslint src
✖ 7 problems (7 errors, 0 warnings)   # Exact 7 pre-existing errors; 0 new errors introduced.
```

### Browser Visual & Responsive Verification (`http://localhost:5173` against live backend `http://127.0.0.1:8000`)

Walked in headless browser at **360×640** (mobile) and **1280×800** (desktop) against the live FastAPI backend (`DEV_SIGN_IN=true`, `.env` loaded via `--env-file ../.env` with Sarvam and Gemini both `ready`, PostgreSQL `dev-db` on `127.0.0.1:5433`, demo SHG *Jai Maa Durga SHG*):

- Verified self-hosted `/fonts/noto-sans-latin-{400,600,700}.woff2` and `/fonts/noto-sans-devanagari-{400,600,700}.woff2` loaded with HTTP `200` and zero external CDN requests.
- Verified zero horizontal overflow at both `360×640` and `1280×800` across Setup, Home, Sadasya (Members), Padadhikari (OfficeBearers), Ledger, Settings, and Meeting Quorum.
- Verified **exactly one** raised 68×68px teal centre mic in the bottom bar on every screen (`360×640` 5-slot bar, `1280×800` sidebar-offset bottom centre, and meeting mode `Back · [Sakhi Mic] · Next`), enabled across Home, Quorum (`Baithak 1 kholiye`), Padadhikari (`OfficeBearers`), Members, Ledger, and Settings.
- Verified live Sakhi voice drawer + Gemini backend integration: tapping the centre mic opens the opaque listening sheet (turmeric pulse ring, SVG waveform, `"Sun rahi hoon…"`, `"Rokiye"` stop button); submitting `"sadasya dikhao"` navigated directly to the live Members screen, and asking `"samooh ki kul bachat kitni hai"` returned a live HTTP `200` Gemini response (`"Jai Maa Durga SHG ki kul bachat 22500 rupey hai."`) with the `Gemini` badge and `Suniye` button.
- Verified Ledger mobile member cards (`360×640`) vs. dense desktop table (`1280×800`), plus live `"Hisaab jaanchiye"` hash-chain check (`Sab hisaab milta hai`).
- Verified Meeting mode (`Home` → `"Meeting shuru kariye"` → `"Baithak 1 kholiye"`): side tabs disappear and BottomBar switches to meeting navigation.
- Caught and fixed during live browser testing:
  1. `GroupApp.tsx` previously kept `micBusy: true` on non-whitelisted screens (`setup`, `quorum`, `officeBearers`, `agenda`, `requests`, `money`, `seal`, `attention`); inverted the check so `micBusy` is only `true` while recording or on dedicated task-mic screens (`turn`, `summary`, `notes`).
  2. Added a StrictMode-safe `listeningRef` guard and cleanup abort in `SakhiButton.tsx` to prevent concurrent `SpeechRecognition.start()` calls on drawer open, plus clearer Hindi guidance distinguishing browser speech permission, unsupported browser, and speech-service network errors.
  3. Two-column form rows misaligned when a left label wrapped to 2 lines; added `items-end` to multi-column form grids (`Setup`, `Settings`, `Members`, `Requests`, `GroupMoney`, `OfficeBearers`).
  4. Made the Sakhi drawer container immediately opaque (`bg-ivory`) and shortened its mobile header subtitle (`"Boliye ya poochhiye"`) and input placeholder (`"Likhiye…"`) so nothing truncates at `360×640`.
  5. Mobile `Stat` cards previously truncated `₹22,500` to `₹2...` in a 2-column 360px grid; stacked icon+label above the full-width rupee figure on `< sm` so all amounts (`10`, `₹22,500`, `₹19,000`, `₹8,000`) display completely.
  6. Added explicit `grid-cols-1` and `min-w-0` to `Card` and responsive grid containers across screens (`Settings`, `Setup`, `Members`, `OfficeBearers`, `Home`, `Requests`, `GroupMoney`, `Summary`, `NotesScreen`, `MemberGrid`, `Enrol`, `Keypad`), eliminating horizontal overflow on `Settings` at `360×640`.

---

## 6. What the Design Wanted That the Code Cannot Do Yet

### Missing data or store functions

1. **Member savings & repayment transaction ledger on her phone (`Hisaab`)**: `store/me.ts` provides her current position (`khata`) and loan schedules (`loans`), and `store/livelihoods.ts` provides her last 20 diary entries (`recent`), but there is no store endpoint returning per-meeting savings/repayment history rows for an individual member with timestamps and sync states. `Hisaab` therefore combines her diary entries, loan schedule instalments, and savings positions from existing stores.
2. **Per-entry offline sync state on her phone**: `store/me.ts` exposes `Kept<T>.stale` (cached in memory when offline) and `store/meeting.ts` exposes `needsAttention()` on the group phone, but individual diary/turn rows do not carry per-row `saved_phone` / `waiting` / `sent` flags from the store.
3. **UPI payment screen & credit-match confirmation**: `store/me.ts` defines `payByUpi(memberId, amount, purpose)` (creating a UPI request link), but no screen uses it yet and `store/me.ts` has no credit-match + `"haan"` confirmation store call. Kept as `FutureAction` (`upi_pay`) so money is never handled without read-back and `"haan"`.
4. **Member dispute / correction request on her phone**: `store/console/books.correction()` exists for console/meeting ledger entries, not for a member raising a dispute from her own phone (`entry_dispute` kept as `FutureAction`).
5. **Her own messages / WhatsApp receipt log**: `store/console/notify.messages()` exists for console, not a member-scoped endpoint (`messages` kept as `FutureAction`).
6. **Sign out on her phone**: `store/session.signOut()` exists in the store, but no screen wires it today (not added to `More`, per section 5).
7. **Practice meeting, receipt dispatch, passbook OCR scan, bank reconciliation, CSV statement import, cut-off sheet import, LokOS workbook export, full group profile, VO dispute escalation, learning lessons, release notes**: no store functions exist yet (all listed in `src/design/futureActions.ts`).

### Missing spoken phrases (shown as text only, not spoken)

| Suggested phrase key | Suggested Roman Hindi (`show`) | Suggested Devanagari (`speak`) | Where used |
| --- | --- | --- | --- |
| `me_help_hisaab` | `Yahaan aapki kamaai diary, loan ki kishtein aur bachat ka hisaab hai.` | `यहाँ आपकी कमाई डायरी, लोन की किस्तें और बचत का हिसाब है।` | `screens/me/Hisaab.tsx` (currently uses `me_help_khata` on Madad tap, `sayOnOpen={false}`) |
| `me_help_reports` | `Yahaan aapki passbook, kamaai ka chart aur lakshya ki pragati hai.` | `यहाँ आपकी पासबुक, कमाई का चार्ट और लक्ष्य की प्रगति है।` | `screens/me/Reports.tsx` (currently uses `route_to_passbook` on Madad tap, `sayOnOpen={false}`) |
| `me_help_more` | `Yahaan bhasha, jaankaari, yojanaayein aur madad milegi.` | `यहाँ भाषा, जानकारी, योजनाएँ और मदद मिलेगी।` | `screens/me/More.tsx` (currently uses `route_to_help` on Madad tap, `sayOnOpen={false}`) |
| `me_empty_hisaab` | `Abhi koi entry darj nahi hai.` | `अभी कोई एंट्री दर्ज नहीं है।` | `screens/me/Hisaab.tsx` |
| `me_empty_income` | `Diary abhi khaali hai. Bolkar ya likhkar pehli entry jodiye.` | `डायरी अभी खाली है। बोलकर या लिखकर पहली एंट्री जोड़िए।` | `screens/me/Income.tsx` |
| `me_mic_denied` | `Mic ki ijaazat nahi mili. Keypad ya likh kar aage badhiye.` | `माइक की इजाज़त नहीं मिली। कीपैड या लिखकर आगे बढ़िए।` | `SakhiButton`, `MicButton` |
| `me_loading` | `Jaankaari load ho rahi hai.` | `जानकारी लोड हो रही है।` | `LoadingState` |

### Voice states without a dedicated machine state

- **No-network specific turn state**: `flow/machine.ts` surfaces network errors through `API_ERROR` (`state.error`) rather than a distinct offline mode; styled cleanly via `ErrorNote` while keeping her unsaved words on screen.
- **Listening stop button on Turn/Summary**: `useTurn` (`flow/useMeetingFlow.ts`) does not expose a `STOP_LISTENING` event distinct from `OPEN_KEYPAD` / `CANCEL`; `MicButton` supports an optional `onStop` prop and `SakhiButton` exposes a live `"Rokiye"` stop button.

### Future buttons audit (`FutureAction` vs. already wired)

- **Already wired (kept as real working buttons, NOT marked "Jald")**:
  - **Phone par suniye** (`Her Home`): already wired to `store/me.callMe` in `screens/me/Khata.tsx` and `MeApp.tsx`.
  - **Console Reports** (`Console Ledger`): already wired to `store/reports.minutesPdf` and `store/reports.annualAccountsPdf` in `screens/console/Ledger.tsx`.
  - **Settings मराठी**: existing `store/language.languages()` ready/`(jald)` logic preserved in `screens/me/Settings.tsx` (`voice/lang/mr/phrases.json` is already present in the repo).
- **Stayed `"Jald"` (`src/design/futureActions.ts`)**: `upi_pay`, `entry_dispute`, `messages`, `learn`, `whats_new`, `practice_meeting`, `send_receipts`, `passbook_scan`, `bank_reconcile`, `statement_import`, `cutoff_sheet`, `lokos_export`, `group_profile`, `vo_escalate`.

---

## 7. Known Limits

- **Her Own Phone (`mode === 'me'`) & native Android flows**: In a desktop/mobile browser with `DEV_SIGN_IN=true`, `app/mode.ts` starts in `console` mode (which shares the meeting screens, Home, Members, OfficeBearers, Ledger, and Settings — all verified live above). `MeApp` (`Khata`, `Hisaab`, `Reports`, `More`, `Loan`, `Income`, `Goals`, `Schemes`, `Approvals`, `Privacy`, `Settings`, `Federation`) activates for a bound personal phone (`device.kind === 'personal'` on Android Capacitor) and is verified through TypeScript, production build, Vitest (246 passing tests), and ESLint.
- **Android verification**: Per section 0 rule 1 and section 11, `frontend/android/` was not modified. Please run `cd frontend && npm run android:sync` and the Gradle debug build (`cd android && ./gradlew assembleDebug` with `JAVA_HOME` set to Android Studio's `jbr`) to verify on an Android device, including Her Own Phone (`MeApp`) and `"Aur bada"` text-size persistence.
