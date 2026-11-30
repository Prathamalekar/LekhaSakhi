# Demo video script (3:00 or less)

Record in OBS with **desktop audio on** so the app's voice is heard. Add an English caption for
every Hindi line. Before recording: `docker compose down -v && docker compose up --build`, open
http://localhost:8080 in Chrome, close other apps that use the mic, and test once at real volume.

| Time | On screen | Said (caption in English) |
|---|---|---|
| **0:00–0:20 · The problem** | Title card, then the Home screen | Voice-over: "An SHG bookkeeper keeps four to seven registers by hand. Members can't read their own passbook. LekhaSakhi lets each member say her payment and hear it back before anything is written." |
| **0:20–0:35 · Start** | Show the empty setup screen, create the group (or tap the demo group), add one member on **Sadasya**, then **Nayi meeting shuru karein**, allow mic, tap members, **Aage** | App: "बैठक शुरू। जो दीदी आई हैं, उनके नाम पर टैप करें।" (*Meeting started. Tap the names of the members who came.*) |
| **0:35–1:05 · Sunita, happy path** | Tap Sunita | App: "सुनीता जी, आज कितना जमा कर रही हैं?" (*Sunita ji, how much are you paying today?*) · Member: "सौ बचत, पाँच सौ किस्त" (*100 savings, 500 instalment*) · App reads back: "…कुल छह सौ रुपये। सही है?" (*…total 600. Is that right?*) · Member: "हाँ" · App: "दर्ज हो गया।" (*Saved.*) Point at the green tile and loan ₹5,000 → ₹4,550. |
| **1:05–1:40 · Meena, a correction** | Tap Meena | Member: "बचत सौ, किस्त डेढ़ सौ" · read-back · Member: "नहीं" (*No*) · App: "कौन सी रकम गलत है?" (*Which amount is wrong?*) · "किस्त" · "सही रकम बोलिए" · "सौ" · new read-back · "हाँ". Caption: *The old amount stays in history as corrected.* |
| **1:40–1:55 · A handled failure** | Tap Rekha, stay silent or talk over each other | App: "बोलिए, या माइक दोबारा दबाइए।" or "एक-एक करके बोलिए।" (*Please speak / one at a time*). Second noisy try opens the keypad: type 100, read-back, "हाँ". |
| **1:55–2:10 · Cash check** | Tap **Meeting band karein** | App: "आज कुल जमा … खजांची जी, नकद गिनकर बोलिए।" (*Today's total is … Treasurer, please count the cash.*) · Treasurer says a number · App: "हिसाब मिल गया।" (*The accounts match.*) or the difference |
| **2:10–2:40 · Under the hood** | Settings screen ("key not set"), then the Ledger + CSV | Voice-over: "No API keys needed: it runs on the browser's own speech. Money is never calculated by AI: our own tested code does every rupee, and nothing is saved until the member says haan. Speech engines plug in behind one interface." |
| **2:40–3:00 · Who it's for** | Home screen | Voice-over: "About 10 crore women in about 92 lakh groups keep these books. Next: offline listening and more languages." |

Checklist after upload: unlisted, plays in a logged-out browser, under 3:00, app voice audible,
English captions on every Hindi line, real voices used with consent.
