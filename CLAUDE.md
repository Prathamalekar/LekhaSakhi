# Bolti Bahi (Round 2)

The full architecture and build guide is the source of truth for this repo.
Read it before any task, and follow its API table, money rules and file structure.

@docs/ARCHITECTURE.md

The meeting-notes feature (Gemini drafts, the group approves by voice) is specified in
docs/NOTES_ARCHITECTURE.md. Read it before touching backend/app/notes or the notes screens.

## Rules for every agent

1. Money is whole rupees in integers, calculated only in backend/app/ledger. Never by an AI model.
2. Nothing is saved until the member confirms it ("haan").
3. Every spoken sentence comes from phrases_hi.json or speak_numbers.py, in Devanagari.
4. The mic is closed while the app speaks.
5. The app must start with no keys. A missing key shows "key not set", never an error page.
6. The API follows the table in docs/ARCHITECTURE.md. Change the table first, then the code.
7. No new dependency without a reason. Pin every version.
8. Run the backend and frontend tests before calling a task done.
9. Never commit .env or any key. Only .env.example (empty values) goes in git.
10. `docker compose up --build` from a fresh clone, with no .env, must serve the main screen at http://localhost:8080.
11. Gemini never writes money or attendance. Those come only from the ledger.
12. Nothing in the notes is approved until the group says "haan" to the read-back.
13. With no GEMINI_API_KEY, everything still works using template notes.
