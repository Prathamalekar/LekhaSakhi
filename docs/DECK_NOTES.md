# Pitch deck notes

Write every point as real text on the slides (not screenshots of text), and export the PDF with
selectable text. One idea per slide.

## 1. Problem
- An SHG bookkeeper keeps four to seven registers by hand at every meeting.
- Members often can't read their own passbook, so they can't check what was written for them.
- Mistakes surface weeks later, when the cash doesn't match.

## 2. Solution: LekhaSakhi (Bolti Bahi)
- Each member **says** her payment in Hindi or Hinglish; the app **reads it back**; she says
  **"haan"**; only then is it saved.
- The meeting ends with a **cash check**: the app says the expected total, the treasurer says
  what she counted, and any difference points to the entries to recheck.

## 3. Users and numbers
- About **10 crore women** in about **92 lakh** self-help groups (our Round 1 numbers).
- Users: the bookkeeper (runs the phone), each member (speaks and confirms), the treasurer (counts).

## 4. What makes it trustworthy
- **AI never touches money.** Our own rule-based, tested code reads the amounts and does every
  rupee. The database refuses fractional rupees.
- **Nothing is saved until "haan".** Corrections keep the old value in an append-only history.
- **Never blocks the meeting.** Noise or silence → ask again → keypad → after three tries, flag for
  recheck and move on.

## 5. Dependencies, and the fallback for each
| Depends on | If it fails or gets costly |
|---|---|
| Browser speech recognition (Chrome/Edge) | Haan/Nahi buttons and number keypad (built). Next: Sarvam or offline Vosk behind the same interface |
| Browser Hindi voice | Every line is shown in large text with a chime (built). Next: Sarvam voice |
| AI helper for messy sentences | Simply off: the core never needs it |
| Hosting | Plain Docker: one command on any laptop or server |

## 6. Cost
- Default path: **₹0**: free browser speech, no API keys.
- If Sarvam listening is switched on: about **₹2.50 per 15-member meeting** (about 5 minutes of
  speech at ₹0.49 a minute).

## 7. Launch plan
- Pilot with a few groups through a federation or CRP (community resource person), one phone per group.
- Measure: time per meeting, corrections per meeting, cash-check mismatches.
- Next: offline listening, more languages, LokOS export once its import format is confirmed.

## 8. Built with
- React + Vite + TypeScript, FastAPI + SQLite, one Docker container.
- Built with Claude Code during the hackathon (add Wispr Flow here if you dictated prompts with it).
