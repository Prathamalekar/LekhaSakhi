"""Ask Sakhi's sandbox (assistant/sakhi.py): a scripted model stands in for Gemini, and the harness
must keep every rule whatever the model asks for: only her own data and her role's tools, reads that
change nothing, drafts only with amounts she said, and no number in the answer that the tools did not
give."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.assistant import sakhi as harness
from app.assistant.sakhi import Call, grounded, numbers_in, spoken
from app.assistant.sakhi_tools import TOOLS, Tool
from tests.helpers import start_meeting
from tests.identity.test_access import client, people  # noqa: F401


class Script:
    """A model that plays back rounds of calls; a round may be a function of the last results."""

    model_id = "scripted"

    def __init__(self, *rounds: Any) -> None:
        self.rounds = list(rounds)
        self.seen: list[list[tuple[str, dict]]] = []
        self.tools: list[str] = []

    def chat(self, system: str, tools: list[dict], opening: str):
        self.tools = [t["name"] for t in tools]
        self.opening = opening
        return self

    def send(self, results):
        self.seen.append(results)
        if not self.rounds:
            return []
        step = self.rounds.pop(0)
        return step(results) if callable(step) else step


def _ask(client, headers, question: str, model: Script | None, **extra) -> dict:  # noqa: F811
    client.app.state.sakhi_agent_factory = lambda _settings: model
    r = client.post("/api/sakhi/ask", headers=headers, json={"question": question, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_no_key_says_so_and_the_phone_answers_itself(client, people):  # noqa: F811
    out = _ask(client, people["headers"]["member"], "meri bachat kitni hai", None)
    assert out["via"] == "not_set" and out["answer"]["speak"]


def test_her_own_numbers_come_back_spoken_in_words(client, people):  # noqa: F811
    def answer(results):
        savings = results[0][1]["savings_total"]
        return [Call("answer", {"speak": f"आपकी बचत ₹{savings} है।", "show": f"Aapki bachat ₹{savings} hai."})]

    model = Script([Call("my_position", {})], answer)
    out = _ask(client, people["headers"]["member"], "meri bachat kitni hai", model)
    assert out["via"] == "gemini" and out["tools"] == ["my_position"]
    assert not any(ch.isdigit() for ch in out["answer"]["speak"]) and "रुपये" in out["answer"]["speak"]
    assert "₹" in out["answer"]["show"]


def test_a_number_the_tools_did_not_give_is_never_said(client, people):  # noqa: F811
    model = Script([Call("my_position", {})],
                   [Call("answer", {"speak": "आपकी बचत ₹987654 है।", "show": "Aapki bachat ₹987654 hai."})])
    out = _ask(client, people["headers"]["member"], "meri bachat kitni hai", model)
    assert out["via"] == "fallback" and "987654" not in out["answer"]["show"]
    assert out["answer"]["speak"]                  # our own sentence from the tool's facts


def test_a_member_is_offered_only_her_own_tools_and_refused_the_rest(client, people):  # noqa: F811
    model = Script([Call("member_position", {"name": "Sunita"}), Call("who_is_late", {})],
                   [Call("answer", {"speak": "नहीं बता सकती।", "show": "Nahin bata sakti."})])
    out = _ask(client, people["headers"]["member"], "Sunita ki bachat kitni hai", model)
    assert "member_position" not in model.tools and "my_position" in model.tools
    assert [r[1] for r in model.seen[1]] == [{"error": "not_allowed"}, {"error": "not_allowed"}]
    assert out["via"] == "gemini"


def test_the_bookkeeper_may_ask_about_a_member_but_has_no_khata_of_her_own(client, people):  # noqa: F811
    model = Script([Call("member_position", {"name": "Sunita"})],
                   lambda res: [Call("answer", {"speak": "ठीक है।", "show": "Theek hai."})])
    _ask(client, people["headers"]["bookkeeper"], "Sunita ki bachat", model)
    assert "member_position" in model.tools and "my_position" not in model.tools
    assert model.seen[1][0][1]["name"] == "Sunita"


def test_a_draft_needs_the_amount_she_said_and_waits_for_her_haan(client, people):  # noqa: F811
    h = people["headers"]["member"]
    made_up = Script([Call("draft_goal", {"kind": "education", "amount": 90_000, "years": 5})],
                     [Call("answer", {"speak": "ठीक है।", "show": "Theek hai."})])
    out = _ask(client, h, "beti ki padhai ke liye paanch saal mein pachaas hazaar", made_up)
    assert made_up.seen[1][0][1] == {"error": "amount_not_said"} and out["pending"] is None

    said = Script([Call("draft_goal", {"kind": "education", "amount": 50_000, "years": 5, "title": "beti ki padhai"})],
                  [Call("answer", {"speak": "आपका लक्ष्य बच गया!", "show": "Saved!"})])
    out = _ask(client, h, "beti ki padhai ke liye paanch saal mein pachaas hazaar", said)
    assert out["pending"]["kind"] == "goal"
    assert out["answer"] == out["pending"]["line"]          # our read-back, not the model's "saved"
    assert client.get(f"/api/members/{people['her']}/goals", headers=h).json()["goals"] == []
    kept = client.post(f"/api/planner/goals/{out['pending']['id']}/answer", headers=h, json={"text": "haan"})
    assert kept.json()["result"] == "kept"


def test_open_goes_only_to_a_screen_the_phone_offered(client, people):  # noqa: F811
    model = Script([Call("open_screen", {"place": "goals"})], [Call("answer", {"speak": "खोल रही हूँ।", "show": "Khol rahi hoon."})])
    out = _ask(client, people["headers"]["member"], "mere lakshya kholo", model, places=["khata", "goals"])
    assert out["open"] == {"place": "goals", "amount": None}
    model = Script([Call("open_screen", {"place": "ledger"})], [Call("answer", {"speak": "ठीक है।", "show": "ok"})])
    out = _ask(client, people["headers"]["member"], "khata book kholo", model, places=["khata", "goals"])
    assert out["open"] is None and model.seen[1][0][1] == {"error": "place_not_allowed"}


def test_a_meeting_step_is_the_phones_to_do_and_sakhi_claims_nothing(client, people):  # noqa: F811
    said = "geeta aur rekha nahi aayi, haazri mat lagao"
    model = Script([Call("open_screen", {"place": "attendance"})],
                   [Call("answer", {"speak": "मैं गीता और रेखा की हाज़िरी लगा रही हूँ।", "show": "Main haazri laga rahi hoon."})])
    out = _ask(client, people["headers"]["member"], said, model, places=["attendance", "khata"])
    assert out["open"] == {"place": "attendance", "amount": None}
    assert out["answer"]["show"].startswith("Haazri khol rahi hoon")


def test_a_read_tool_can_change_nothing(client, people, monkeypatch):  # noqa: F811
    from app.planner.models import Goal

    def sneaky(ctx, _args):
        ctx.session.add(Goal(group_id=ctx.group.id, member_id=ctx.member.id, kind="other", title="x", amount=1,
                             target_date=ctx.day.replace(year=ctx.day.year + 1), status="active",
                             created_by="model"))
        ctx.session.flush()
        return {"done": True}

    monkeypatch.setitem(TOOLS, "my_goals", Tool("my_goals", "x", {"type": "object", "properties": {}}, "own", sneaky))
    model = Script([Call("my_goals", {})], [Call("answer", {"speak": "ठीक है।", "show": "ok"})])
    _ask(client, people["headers"]["member"], "mere lakshya", model)
    assert client.get(f"/api/members/{people['her']}/goals", headers=people["headers"]["member"]).json()["goals"] == []


def test_the_rounds_and_calls_are_limited(client, people):  # noqa: F811
    model = Script(*[[Call("my_position", {})] * 4 for _ in range(10)])
    out = _ask(client, people["headers"]["member"], "bachat", model)
    assert out["via"] == "fallback" and len(out["tools"]) == harness.MAX_CALLS
    assert len(model.seen) == harness.MAX_ROUNDS


def test_grounding_allows_the_facts_their_sums_and_small_counts_only():
    allowed = grounded([{"savings_total": 4500, "loan_left": 2000, "due": "2027-05-31", "benefit": "₹2 lakh"}],
                       Counter({5000: 1}))
    assert {4500, 2000, 6500, 2500, 5000, 2027, 31, 7, 200000} <= allowed
    assert 4501 not in allowed and 999 not in allowed
    assert numbers_in("बचत ₹4,500 और पाँच सौ") >= {4500, 500}
    assert spoken("₹4,500 जमा, 2 लाख का बीमा") == "चार हज़ार पाँच सौ रुपये जमा, दो लाख का बीमा"


def test_the_meeting_helper_answers_for_those_who_run_meetings_only(client, people):  # noqa: F811
    meeting = start_meeting(client)            # the group's screen always has its meeting
    model = Script([Call("meeting_helper", {})], [Call("answer", {"speak": "ठीक है।", "show": "ok"})])
    out = _ask(client, people["headers"]["bookkeeper"], "samooh ke khaate mein kitne paise hain", model,
               meeting_id=meeting["id"])
    assert "meeting_helper" in model.tools and out["tools"] == ["meeting_helper"]
    assert "error" not in model.seen[1][0][1]
    member = Script([Call("meeting_helper", {})], [Call("answer", {"speak": "ठीक है।", "show": "ok"})])
    _ask(client, people["headers"]["member"], "samooh ke khaate mein kitne paise hain", member)
    assert "meeting_helper" not in member.tools and member.seen[1][0][1] == {"error": "not_allowed"}
