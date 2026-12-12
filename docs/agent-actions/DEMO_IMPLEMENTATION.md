# Demo implementation: Sakhi drives the app (about 2 hours)

For: Pratham and the local coding agents. Read [README.md](README.md) first. Do the steps in order; each
ends with a check. Time boxes add up to about 2 hours. Goal of the demo: on the group screens, saying
"nayi meeting shuru karo" walks to the meeting screen step by step, points at the start button and
presses it after "ispe click karo"; "WhatsApp kahan hai" says the path.

Files (new unless marked):

| Step | File | What |
| --- | --- | --- |
| 1 | `backend/app/assistant/ui_map.json` | the UI map (also copied to `frontend/src/agent/uiMap.json`) |
| 2 | `backend/app/assistant/ui_map.py` | load, path search, checks |
| 3 | `backend/app/assistant/sakhi_tools.py` (edit) | the four UI tools; `SakhiCtx.steps`, `SakhiCtx.screen` |
| 4 | `backend/app/assistant/sakhi.py`, `backend/app/routes/sakhi.py` (edit) | pass screen/pointed in, steps out |
| 5 | `backend/tests/assistant/test_ui_tools.py` | tests with a scripted model |
| 6 | `backend/scripts/scripted_sakhi.py` | a fake Gemini for offline manual testing |
| 7 | `frontend/src/agent/{registry.ts,runner.ts,uiMap.json}` + tests | the phone side |
| 8 | screens (edit) + `SakhiButton.tsx` (edit) | register 6 actions; run the steps |

## Step 0 (5 min): look around

Read `backend/app/assistant/sakhi.py` (the loop: `converse`, `run_tool`, `_finish`),
`backend/app/assistant/sakhi_tools.py` (the `Tool` dataclass, `SakhiCtx`, `TOOLS`, `open_screen`),
`backend/app/routes/sakhi.py` (`SakhiIn`, `SakhiOut`), `frontend/src/store/sakhi.ts` (`SakhiReply`),
`frontend/src/components/SakhiButton.tsx` (where `reply.open` is handled) and `frontend/src/app/GroupApp.tsx`
(`screen` state, `nav`). New phrases: write them to a JSON file and merge with
`python3 -c` code that loads `backend/app/voice/lang/hi/phrases.json`, refuses existing keys, and writes
`json.dumps(d, ensure_ascii=False, indent=2) + "\n"`.

## Step 1 (15 min): the UI map

`backend/app/assistant/ui_map.json`. Ids are `<screen>.<thing>`. `to` = the screen a nav action opens.
`kind`: nav | read | save | sign. Labels are the button text she sees.

```json
{
  "version": 1,
  "home": "me.home",
  "screens": {
    "me.home": {"label": "Mera khata"},
    "group.home": {"label": "Samooh"},
    "group.members": {"label": "Sadasya"},
    "group.ledger": {"label": "Ledger"},
    "group.settings": {"label": "Settings"},
    "group.quorum": {"label": "Baithak kholna"}
  },
  "actions": {
    "me.open_group":        {"screen": "me.home",       "label": "Samooh sambhaliye", "kind": "nav", "to": "group.home"},
    "group.tab_home":       {"screen": "*group",        "label": "Home",              "kind": "nav", "to": "group.home"},
    "group.tab_members":    {"screen": "*group",        "label": "Sadasya",           "kind": "nav", "to": "group.members"},
    "group.tab_ledger":     {"screen": "*group",        "label": "Ledger",            "kind": "nav", "to": "group.ledger"},
    "group.tab_settings":   {"screen": "*group",        "label": "Settings",          "kind": "nav", "to": "group.settings"},
    "group.back_to_me":     {"screen": "*group",        "label": "Mera khata",        "kind": "nav", "to": "me.home"},
    "group.start_meeting":  {"screen": "group.home",    "label": "Nayi baithak shuru", "kind": "save", "to": "group.quorum",
                             "description": "Start today's meeting. Office bearers then approve on their own phones."},
    "members.whatsapp":     {"screen": "group.members", "label": "WhatsApp", "kind": "read",
                             "description": "Open one member's mobile, WhatsApp receipt and message choices.",
                             "args": {"member": "the member's name"}}
  }
}
```

`"*group"` means "on every `group.*` screen" (the bottom tabs). Check the real button labels in
`GroupApp.tsx` and the console screens and fix the map to match (the start-meeting button's exact text).

## Step 2 (15 min): `ui_map.py`

```python
"""The app's UI map: screens, the actions on each, and where a navigation action leads.
Plain code finds paths; the model never guesses a route."""
from __future__ import annotations

import json
from collections import deque
from functools import lru_cache
from pathlib import Path

MAP_FILE = Path(__file__).with_name("ui_map.json")


@lru_cache(maxsize=1)
def ui_map() -> dict:
    return json.loads(MAP_FILE.read_text(encoding="utf-8"))


def on_screen(action: dict, screen: str) -> bool:
    where = action["screen"]
    return where == screen or (where.startswith("*") and screen.startswith(where[1:] + "."))


def actions_on(screen: str) -> dict[str, dict]:
    return {k: a for k, a in ui_map()["actions"].items() if on_screen(a, screen)}


def path(start: str, goal: str) -> list[str] | None:
    """Nav action ids that lead from `start` to `goal` (breadth-first: the fewest taps), or None."""
    if start == goal:
        return []
    seen, queue = {start}, deque([(start, [])])
    while queue:
        screen, steps = queue.popleft()
        for aid, a in actions_on(screen).items():
            nxt = a.get("to")
            if a["kind"] != "nav" or not nxt or nxt in seen:
                continue
            if nxt == goal:
                return steps + [aid]
            seen.add(nxt)
            queue.append((nxt, steps + [aid]))
    return None


def where(action_id: str, start: str) -> list[str] | None:
    """The button labels to tap, in order, to reach and press `action_id`."""
    action = ui_map()["actions"].get(action_id)
    if action is None:
        return None
    target = action["screen"] if not action["screen"].startswith("*") else start
    route = path(start, target)
    if route is None:
        return None
    return [ui_map()["actions"][a]["label"] for a in route] + [action["label"]]
```

Check: `python -c "from app.assistant.ui_map import where; print(where('group.start_meeting', 'me.home'))"`
prints `['Samooh sambhaliye', 'Nayi baithak shuru']`.

## Step 3 (25 min): the UI tools

In `sakhi_tools.py`: add to `SakhiCtx` two fields, `screen: str = "me.home"`, `pointed: str | None = None`,
and `steps: list[dict[str, Any]] = field(default_factory=list)`. Then:

```python
from . import ui_map as um

UI_KINDS = ("nav", "read", "save")          # "sign" is never pressed by the agent


def _now_on(ctx: SakhiCtx) -> str:
    """Where the phone will be after the steps planned so far."""
    for step in reversed(ctx.steps):
        if step["op"] == "go_to":
            return step["screen"]
    return ctx.screen


def go_to(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    screen = str(args.get("screen", ""))
    if screen not in um.ui_map()["screens"]:
        raise ToolRefused("unknown_screen")
    route = um.path(_now_on(ctx), screen)
    if route is None:
        raise ToolRefused("no_way_there")
    ctx.steps.append({"op": "go_to", "screen": screen, "via": route})
    return {"now_on": screen, "taps": [um.ui_map()["actions"][a]["label"] for a in route],
            "actions_here": {k: a["label"] for k, a in um.actions_on(screen).items()}}


def point(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    aid = str(args.get("action", ""))
    action = um.ui_map()["actions"].get(aid)
    if action is None or not um.on_screen(action, _now_on(ctx)):
        raise ToolRefused("not_on_this_screen")      # the model must go_to first
    ctx.steps.append({"op": "point", "action": aid, "args": args.get("args") or {}})
    return {"pointed": aid, "label": action["label"], "she_must_say_yes": action["kind"] == "save"}


def press(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    aid = str(args.get("action", ""))
    action = um.ui_map()["actions"].get(aid)
    if action is None or action["kind"] not in UI_KINDS or not um.on_screen(action, _now_on(ctx)):
        raise ToolRefused("cannot_press")
    if action["kind"] == "save" and ctx.pointed != aid:
        point(ctx, args)                               # a save is pointed at and asked, never pressed blind
        return {"asked_her": aid, "pressed": False}
    ctx.steps.append({"op": "press", "action": aid, "args": args.get("args") or {}})
    return {"pressed": aid, "result": "the phone does it now; you will see the new screen next turn"}


def where_is(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    labels = um.where(str(args.get("action", "")), ctx.screen)
    if labels is None:
        raise ToolRefused("unknown_action")
    ctx.lines.append(say("sakhi_where", path=Line(", phir ".join(labels), ", phir ".join(labels))))
    return {"tap_in_order": labels}
```

Add to `TOOLS` (need `ANY`: the server routes still check her role when the button runs):

```python
    Tool("go_to", "Walk her phone to a screen, tapping each step on screen. Screens: "
         + ", ".join(um.ui_map()["screens"]), _obj({"screen": STR}, ["screen"]), ANY, go_to),
    Tool("point", "Show her one button on the current screen and say its name.",
         _obj({"action": STR, "args": {"type": "object"}}, ["action"]), ANY, point),
    Tool("press", "Press a button for her, exactly as if she tapped it. A button that saves is only pointed at "
         "until she says yes or 'ispe click karo'.", _obj({"action": STR, "args": {"type": "object"}}, ["action"]), ANY, press),
    Tool("where_is", "Tell her which buttons to tap, in order, to reach an action.", _obj({"action": STR}, ["action"]), ANY, where_is),
```

Phrase to add (step 0's way): `"sakhi_where": {"speak": "ऐसे जाइए: {path}।", "show": "Aise jaaiye: {path}."}`.

## Step 4 (15 min): wire screen, pointed and steps through

- `routes/sakhi.py`: `SakhiIn` gets `screen: str | None = None` and `pointed: str | None = None`;
  `SakhiOut` gets `steps: list[StepOut] = []` with
  `class StepOut(BaseModel): op: str; screen: str | None = None; via: list[str] = []; action: str | None = None; args: dict[str, str] = {}`.
- `ask_sakhi(...)` takes `screen` and `pointed`, stores them in `SakhiCtx`; `SakhiResult` gets
  `steps: list` (copy `ctx.steps` in `converse` and `_finish`, like `opened`).
- In `converse`, add to `opening`: `f"Her phone is on screen: {ctx.screen}. Pointed at: {ctx.pointed}. "
  f"Actions here: {list(um.actions_on(ctx.screen))}"`.
- Add to `SYSTEM`: "To do something in the app for her, use go_to, point and press with the ids from
  the UI map. Never press a button that saves before she said yes; point at it and ask 'dabaun?'."
- Regenerate: `cd backend && .venv/bin/python -m app.contract && cd ../frontend && npm run api:types`.

## Step 5 (15 min): tests with a scripted model

`backend/tests/assistant/test_ui_tools.py`. The harness takes any object with `model_id` and
`chat(system, tools, opening) -> Chat` where `Chat.send(results) -> list[Call]`
(see existing `tests/assistant/` for a fake; reuse it). Cases:
1. Paths use nav actions only: `path('me.home', 'group.members') == ['me.open_group', 'group.tab_members']`,
   and `path('me.home', 'group.quorum') is None` (only the start-meeting button, a save, leads there).
2. Script: round 1 `[go_to(group.home), press(group.start_meeting)]`, round 2 `[answer]` → `steps` has a
   `go_to` and a `point` (not a press), because she has not said yes.
3. Same with `pointed="group.start_meeting"` in the request → the step is `press`.
4. `point` on an action of another screen → the result has `error: not_on_this_screen`.
5. `where_is(members.whatsapp)` from `me.home` → `["Samooh sambhaliye", "Sadasya", "WhatsApp"]`.
6. Every action's `screen` exists (or is a `*` prefix of one) and every screen is reachable from `home`.

## Step 6 (10 min): a fake Gemini for the plane

`backend/scripts/scripted_sakhi.py`: builds the app and sets `app.state.sakhi_agent_factory` to a
scripted agent that maps words to calls ("meeting" → go_to group.home + press group.start_meeting;
"whatsapp kahan" → where_is members.whatsapp; "ispe"/"click"/"haan" → press the pointed action), then
`answer` with a short fixed line. Run: `cd backend && DATABASE_URL=... SEED_ON_START=true DEV_SIGN_IN=true
.venv/bin/uvicorn scripts.scripted_sakhi:app --port 8001` and the web app with its `/api` proxy on 8001.

## Step 7 (25 min): the phone side

`frontend/src/agent/uiMap.json`: a copy of the server's file (a test compares them:
`expect(phone).toEqual(server)` reading `../../../backend/app/assistant/ui_map.json` with `node:fs`).

`frontend/src/agent/registry.ts`:

```ts
// Buttons register their own run function; the agent calls the same function. One source per action.
import { useEffect, useRef } from 'react'

type Run = (args: Record<string, string>) => void | Promise<void>
interface Entry { run: Run; element: () => HTMLElement | null; enabled: () => boolean }
const mounted = new Map<string, Entry>()
let screen = 'me.home'
let pointed: string | null = null

export const agent = {
  setScreen(s: string) { screen = s },
  screen: () => screen,
  pointed: () => pointed,
  point(id: string | null) {
    document.querySelectorAll('[data-agent-pointed]').forEach((e) => e.removeAttribute('data-agent-pointed'))
    pointed = id
    const el = id ? mounted.get(id)?.element() : null
    if (el) { el.setAttribute('data-agent-pointed', ''); el.scrollIntoView({ behavior: 'smooth', block: 'center' }) }
  },
  async press(id: string, args: Record<string, string> = {}) {
    const entry = mounted.get(id)
    if (!entry || !entry.enabled()) return false
    await entry.run(args)
    return true
  },
  visible: () => [...mounted.keys()],
}

/** In a screen: `const ref = useAgentAction('group.start_meeting', start)`, then `<Button ref={ref} onClick={() => start({})}>`. */
export function useAgentAction<T extends HTMLElement>(id: string, run: Run, enabled = true) {
  const ref = useRef<T>(null)
  const latest = useRef({ run, enabled })
  latest.current = { run, enabled }
  useEffect(() => {
    mounted.set(id, { run: (a) => latest.current.run(a), element: () => ref.current, enabled: () => latest.current.enabled })
    return () => { mounted.delete(id) }
  }, [id])
  return ref
}
```

CSS (in `index.css`): `[data-agent-pointed] { outline: 4px solid var(--color-turmeric, #e0a526); outline-offset: 4px; }`.
If `Button` (components/ui.tsx) does not forward refs, wrap it: `<span ref={ref}><Button .../></span>`.

`frontend/src/agent/runner.ts`:

```ts
import { agent } from './registry'
import type { Line } from '../store/types'

export interface Step { op: 'go_to' | 'point' | 'press'; screen?: string | null; via?: string[]; action?: string | null; args?: Record<string, string> }
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** Runs the server's steps on screen, one at a time, each highlighted. Stops at the first that cannot run. */
export async function runSteps(steps: Step[], speak: (l: Line) => Promise<void>, wait = 600): Promise<string | null> {
  for (const step of steps) {
    if (step.op === 'go_to') {
      for (const id of step.via ?? []) {
        agent.point(id); await pause(wait)
        if (!(await agent.press(id))) return id          // not on screen or greyed out: say so and stop
        await pause(wait)
      }
    } else if (step.op === 'point' && step.action) {
      agent.point(step.action)
      await speak({ speak: 'यह रहा। दबाऊँ?', show: 'Yeh raha. Dabaun?' })
    } else if (step.op === 'press' && step.action) {
      agent.point(step.action); await pause(wait)
      if (!(await agent.press(step.action, step.args ?? {}))) return step.action
      agent.point(null)
    }
  }
  return null
}
```

(Move the fixed line into the phone's phrase file the way other `me_` phrases are, if time allows.)
Test `runner.test.ts`: register two fake actions with the registry's functions directly (no React), run
`[{op:'go_to', via:['a']}, {op:'press', action:'b'}]`, assert both runs were called in order; a disabled
action stops the run and returns its id.

## Step 8 (20 min): wire the screens and the Sakhi button

- `store/sakhi.ts`: send `screen: agent.screen()` and `pointed: agent.pointed()` in the body (screens may
  import `agent/` only through store: add `export { agent } from '../agent/registry'` to a store file, or
  keep `agent/` imports inside `store/` and `components/`; check `src/architecture.test.ts` and add
  `'agent'` to the allowed folders for screens if needed). Add `steps` to `SakhiReply`.
- `SakhiButton.tsx`: where `reply.open` is handled, also `await runSteps(reply.steps ?? [], speak)`.
  Before asking the server: if `agent.pointed()` and her words are yes or contain
  `click|dabao|ispe|press`, press the pointed action locally (no server needed).
- Screens: call `agent.setScreen(...)` when the screen changes (`GroupApp.tsx`: `group.home`,
  `group.members`, ... from its `screen` state; `MeApp.tsx`: `me.home`). Register the actions of the
  map: the "Samooh sambhaliye" tile, the four bottom tabs and "Mera khata" (in `PhoneFrame`/`AppShell`),
  the start-meeting button, and each member's WhatsApp button (`members.whatsapp`: `run` picks the member
  whose `name_roman` matches `args.member`).
- Check by hand with step 6's scripted server: say or type "nayi meeting shuru karo": the tabs light up
  in turn, the start button is outlined, Sakhi asks "Dabaun?"; "ispe click karo" starts the meeting the
  same way a tap does (the quorum screen opens).

## Done means

- `pytest tests/assistant` and `npx vitest run` pass; `npx tsc --noEmit -p .` is clean; contract regenerated.
- The scripted demo works in the browser. Online with a real `GEMINI_API_KEY` the same steps come from Gemini.
- Nothing committed: Pratham reviews and decides.
