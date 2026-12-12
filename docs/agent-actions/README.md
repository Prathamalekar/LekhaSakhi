# Sakhi drives the app: how it works

For: Pratham and the local coding agents working offline. Read this file, then
[DEMO_IMPLEMENTATION.md](DEMO_IMPLEMENTATION.md) (the 2-hour build, step by step, with code).
Third-party docs for offline use are in [reference/](reference/) (not committed; see the list at the end).

## The idea in one paragraph

She says "nayi meeting shuru karo". Gemini (on our server, online only) decides which app actions to use.
The phone carries them out on screen: it taps through the screens to the right place (each step
highlighted), points at the button and asks "Dabaun?". When she says "ispe click karo" or "haan", the
phone runs **the same function the button runs when she taps it**. Nothing different happens because the
agent did it.

## The standard this follows (option B)

The app publishes its own actions as tools (the approach behind Apple App Intents, Android App Actions
and the WebMCP draft: `reference/webmcp-README.md`). Each tool is described in **MCP's tool format**:
name, description, `inputSchema` (JSON Schema) and annotations such as `readOnlyHint` and
`destructiveHint` (`reference/mcp-tools-spec.md`). We use MCP's *format* now; a real MCP server can
publish the same list later. We do **not** click by looking at the screen (computer use): it breaks
whenever a screen changes and cannot promise the same event as her own tap.

## The four pieces

```
 she speaks ─▶ phone: text + {screen, pointed, visible actions} ─▶ POST /api/v1/sakhi/ask
                                                                        │
                                       server: Sakhi harness (assistant/sakhi.py) + Gemini
                                       tools: server tools (her khata, loans...)  +  UI tools
                                       UI tools are checked against the UI map and become `steps`
                                                                        │
 phone ◀── answer + steps [{go_to}, {point}, {press}] ◀────────────────┘
   └─ runner: shortest path on the UI map, taps each nav action (highlighted), points, asks, presses
```

1. **UI map** (`ui_map.json`, one file, copied to the phone): every screen, every action on it, and
   which screen a navigation action leads to. Plain code (breadth-first search) finds the path; the AI
   never guesses a route. `where_is(action)` returns the button names in order, which Sakhi can say aloud.
2. **Action registry on the phone** (`frontend/src/agent/registry.ts`): a button registers itself with
   `useAgentAction(id, run)`. Its `onClick` and the agent both call `run`. The registry knows what is
   mounted, enabled or disabled right now.
3. **UI tools for Gemini** (in `backend/app/assistant/sakhi_tools.py`): `go_to(screen)`,
   `point(action)`, `press(action)`, `where_is(action)`. On the server they only check the request
   against the UI map and her role, and add a step to the answer. The phone does the work.
4. **Runner on the phone** (`frontend/src/agent/runner.ts`): runs the steps one by one, highlighted.
   A press of anything that saves waits for her "ispe click karo" or "haan".

### Why the server does not wait for the phone in the middle of a turn (the demo design)

The fully general loop (Vercel AI SDK, AG-UI: `reference/ai-sdk-tool-usage-client.md`,
`reference/ag-ui-llms-full.txt`) pauses the model, lets the client run a tool and resumes with the
result. For screen navigation the result is known in advance from the UI map, so the demo plans the whole
turn in **one request**: the server answers UI tools from the map ("now on screen X; actions here: ..."),
and the phone reports the real screen at the start of the next turn. This keeps the server stateless (no
conversation stored between requests) and needs no new protocol. Upgrade path, if needed later: return
`needs_client: true` with the pending calls, keep the Gemini contents (with thought signatures,
`reference/gemini-function-calling.md`) for a minute, and resume on `POST /sakhi/ask/{turn}/results`.

## Safety (the six rules stay)

| Action kind (`kind` in the UI map) | What the agent may do |
| --- | --- |
| `nav` (open a screen) | freely, step by step on screen |
| `read` (Suniye, open a report) | press freely |
| `save` (anything that writes) | only point and ask; the press waits for her "ispe click karo"/"haan"; the app's own read-back and "haan" card still follow |
| `sign` (passkey, QR approval) | never pressed: the agent brings her there; only her finger signs |

- Amounts: the agent may fill an amount only if our parser heard her say it (`SakhiCtx.heard_amount`).
- Roles: every server route still checks `routes/access.py`; the agent can never do more than she can.
- The UI map is data: a test fails if an action in it is not registered by any screen, or a screen
  cannot be reached from home.
- Online only. Offline the Sakhi button keeps today's behaviour (keyword rules, "... kholo").

## Rules for the local agents (from CLAUDE.md; obey them)

- Do not commit or push; Pratham decides. Do not run `docker compose down -v`. Never read `.env`.
- Money is whole rupees as int; every spoken line comes from `backend/app/voice/lang/hi/phrases.json`
  via `say()` (Devanagari `speak`, Roman `show`). Add phrases with the script in DEMO step 0, never by hand.
- A route change needs `cd backend && .venv/bin/python -m app.contract`, then
  `cd frontend && npm run api:types`.
- Screens import data only from `frontend/src/store/` (`src/architecture.test.ts` enforces it).
- Tests: backend `cd backend && PGPASSWORD=lekhasakhi .venv/bin/python -m pytest -q -p no:cacheprovider tests/assistant`
  (needs `docker compose --profile dev up -d dev-db`, which works offline once the image is there);
  frontend `cd frontend && npx vitest run --maxWorkers=2 && npx tsc --noEmit -p .`.
- Gemini is not reachable on a plane: build and test with the scripted fake agent (DEMO step 6).

## Offline checklist (do before leaving)

- [ ] Docker Desktop running once with `dev-db` started (image cached).
- [ ] `backend/.venv` and `frontend/node_modules` present (they are).
- [ ] The google-genai SDK source is in `backend/.venv/lib/python3.12/site-packages/google/genai/` (offline API reference).
- [ ] The uncommitted redesign and step 4/5 screens are in the working tree; the agents build on top of them.

## reference/ (downloaded 2026-12-12)

| File | What for |
| --- | --- |
| `gemini-function-calling.md` | Gemini function calling: declarations, modes, multi-turn, thought signatures |
| `gemini-thinking-thought-signatures.md`, `gemini-docs-index.txt` | index of every Gemini doc page |
| `google-genai-python-README.md` | the Python SDK we use (`google.genai`, `types.FunctionDeclaration`) |
| `mcp-tools-spec.md` | MCP tool format: `name`, `description`, `inputSchema`, `annotations` |
| `mcp-llms-full.txt` | the whole MCP documentation (2.6 MB) |
| `webmcp-README.md` | web pages publishing tools to agents (the pattern we copy in the app) |
| `ag-ui-llms-full.txt`, `ai-sdk-tool-usage-client.md` | client-side tools in agent loops (upgrade path) |
| `react-useSyncExternalStore.md` | the React hook the registry uses |
| `fastapi-README.md` | FastAPI basics |
