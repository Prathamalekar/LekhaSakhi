"""Meeting summaries and open questions: our code says attendance and money; Gemini only the discussion."""

import pytest
from fastapi.testclient import TestClient

from app.assistant import summarizer as summarizer_module
from app.main import create_app
from app.notes.gemini_client import DraftError
from app.core.settings import Settings
from tests.helpers import member_ids, start_meeting


class FakeSummarizer:
    model_id = "fake-gemini"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def answer(self, notes, question):
        self.calls.append((notes, question))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def make(fresh_db, monkeypatch):
    monkeypatch.setattr(summarizer_module, "_cache", {})
    clients = []

    def build(summarizer=None):
        app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))
        app.state.assistant_router_factory = lambda _s: None
        app.state.assistant_summarizer_factory = lambda _s: summarizer
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        ids = member_ids(c)
        meeting = start_meeting(c, date="2026-11-30")["id"]
        c.put(f"/api/meetings/{meeting}/attendance", json={"present_member_ids": [ids["Sunita"], ids["Rekha"], ids["Meena"]]})
        tx = c.post("/api/transactions", json={"meeting_id": meeting, "member_id": ids["Sunita"], "savings": 100, "repayment": 500}).json()
        c.post(f"/api/transactions/{tx['id']}/confirm")
        for line in ["मीना को अगले महीने दो हज़ार का लोन चाहिए बकरी के लिए", "अगली बैठक पाँच तारीख को पंचायत भवन में"]:
            c.post(f"/api/meetings/{meeting}/utterances", json={"kind": "discussion", "text": line})
        c.post(f"/api/meetings/{meeting}/notes/draft", json={})
        return c, meeting

    yield build
    for c in clients:
        c.__exit__(None, None, None)


def ask(c, meeting, question):
    r = c.post("/api/assistant/ask", json={"question": question, "meeting_id": meeting})
    assert r.status_code == 200, r.text
    return r.json()


LEAD = ("तीस नवंबर की बैठक में तीन दीदी आईं। आज कुल बचत सौ रुपये, किस्त पाँच सौ रुपये। नकद की गिनती नहीं हुई।")


def test_summary_without_a_key_is_built_by_our_code(make):
    c, meeting = make(None)
    out = ask(c, meeting, "आज की बैठक का सारांश बताओ")
    assert (out["tool"], out["via"]) == ("meeting_summary", "rules")
    assert out["answer"]["speak"].startswith(LEAD)
    assert "मीना, दो हज़ार रुपये का लोन" in out["answer"]["speak"] and "पाँच दिसंबर" in out["answer"]["speak"]


def test_gemini_gets_the_notes_without_the_ledger_and_answers_the_question(make):
    fake = FakeSummarizer([("मीना ने बकरी के लिए दो हज़ार का लोन माँगा। अगली बैठक पाँच तारीख को है।",
                            "Meena ne bakri ke liye do hazaar ka loan maanga. Agli baithak 5 tareekh ko hai.")])
    c, meeting = make(fake)
    out = ask(c, meeting, "बैठक में किस बात पर चर्चा हुई?")
    notes_sent, question = fake.calls[0]
    for key in ("money_summary", "attendance", "corrections", "meta"):
        assert key not in notes_sent                       # the ledger part never reaches the model
    assert "loan_requests" in notes_sent and question == "बैठक में किस बात पर चर्चा हुई?"
    assert (out["via"], out["model"]) == ("gemini", "fake-gemini")
    assert out["answer"]["speak"] == LEAD + " मीना ने बकरी के लिए दो हज़ार का लोन माँगा। अगली बैठक पाँच तारीख को है।"


def test_a_money_sentence_from_the_model_is_removed(make):
    fake = FakeSummarizer([("आज सुनीता ने सौ रुपये बचत जमा की। मीना को लोन चाहिए।", "Sunita ne 100 bachat jama ki. Meena ko loan chahiye.")])
    c, meeting = make(fake)
    out = ask(c, meeting, "summary batao")
    assert "सुनीता ने सौ रुपये बचत" not in out["answer"]["speak"] and "मीना को लोन चाहिए।" in out["answer"]["speak"]
    assert "summary_money_sentence_removed" in out["notes"]


def test_the_same_question_is_answered_from_the_cache(make):
    fake = FakeSummarizer([("मीना को लोन चाहिए।", "Meena ko loan chahiye.")])
    c, meeting = make(fake)
    ask(c, meeting, "बैठक का सारांश")
    ask(c, meeting, "बैठक का सारांश")
    assert len(fake.calls) == 1


def test_gemini_failure_falls_back_to_our_summary(make):
    c, meeting = make(FakeSummarizer([DraftError("server", "503")]))
    out = ask(c, meeting, "बैठक का सारांश")
    assert out["answer"]["speak"].startswith(LEAD) and "gemini_server" in out["notes"]
    assert "मीना, दो हज़ार रुपये का लोन" in out["answer"]["speak"]
