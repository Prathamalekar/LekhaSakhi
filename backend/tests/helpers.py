"""Small helpers shared by the API tests."""

from __future__ import annotations

from tests.authenticator import Authenticator

POSTS = ("president", "secretary", "treasurer")
OFFICE_BEARERS = {"president": "Sunita", "secretary": "Kamla", "treasurer": "Rekha"}


def member_ids(client) -> dict[str, str]:
    """Each member's id (a ULID), by Roman name, as the app returns them."""
    return {m["name_roman"]: m["id"] for m in client.get("/api/group").json()["members"]}


class Bearers:
    """The demo group's three office bearers, each with her own phone (a software authenticator)."""

    def __init__(self, client, names: dict[str, str] | None = None):
        ids = member_ids(client)
        if names is None:     # the demo group's three, or else the group's first three members
            names = OFFICE_BEARERS if set(OFFICE_BEARERS.values()) <= set(ids) else dict(zip(POSTS, ids))
        r = client.put("/api/office-bearers", json={role: ids[name] for role, name in names.items()})
        assert r.status_code == 200, r.text
        self.client = client
        self.person = {ob["role"]: ob["person_id"] for ob in r.json()["office_bearers"]}
        self.phone = {role: Authenticator() for role in POSTS}
        for role in POSTS:
            options = client.post(f"/api/people/{self.person[role]}/passkeys/options").json()
            done = client.post(f"/api/people/{self.person[role]}/passkeys",
                               json={"credential": self.phone[role].create(options)})
            assert done.status_code == 200, done.text

    def sign(self, proposal_id: str, role: str, decision: str = "approve", reason: str = "", expect: int = 200):
        """She hears the proposal, touches her fingerprint, and her phone sends the signature."""
        options = self.client.post(f"/api/proposals/{proposal_id}/signatures/options",
                                   json={"person_id": self.person[role]})
        if options.status_code != 200:
            assert options.status_code == expect, options.text
            return options.json()
        r = self.client.post(f"/api/proposals/{proposal_id}/signatures",
                             json={"credential": self.phone[role].get(options.json()), "decision": decision,
                                   "reason": reason})
        assert r.status_code == expect, r.text
        return r.json()

    def approve(self, proposal_id: str, *roles: str) -> dict:
        out = {}
        for role in roles or POSTS:
            out = self.sign(proposal_id, role)
        return out


def bearers_of(client) -> Bearers:
    """The office bearers of the client's group, appointed with phones the first time they are needed."""
    bearers = getattr(client, "_bearers", None)
    if bearers is None or not client.get("/api/office-bearers").json()["locked"]:
        bearers = client._bearers = Bearers(client)
    return bearers


def start_meeting(client, bearers: Bearers | None = None, start_new: bool = False, date: str | None = None,
                  opened: bool = True) -> dict:
    """Start (or resume) a meeting; then the three office bearers open it with their fingerprints."""
    body: dict = {"start_new": start_new} | ({"date": date} if date else {})
    r = client.post("/api/meetings", json=body)
    assert r.status_code == 200, r.text
    meeting = r.json()
    if opened and meeting["status"] == "opening":
        (bearers or bearers_of(client)).approve(meeting["opening_proposal_id"])
        meeting = client.get(f"/api/meetings/{meeting['id']}").json() | {"resumed": meeting["resumed"]}
        assert meeting["status"] == "open", meeting
    return meeting


# Her spoken "haan" to today's consent notice: no member is added without it (registry.members).
from app.identity.consent import NOTICE_VERSION  # noqa: E402

WITH_CONSENT = {"consent": {"purposes": ["keep_records"], "said": "haan", "notice_version": NOTICE_VERSION}}
