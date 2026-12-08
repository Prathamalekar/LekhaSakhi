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

    def __init__(self, client, names: dict[str, str] = OFFICE_BEARERS):
        ids = member_ids(client)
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


def start_meeting(client, bearers: Bearers | None = None, start_new: bool = False) -> dict:
    """Start (or resume) today's meeting. With office bearers, they open it with their fingerprints."""
    meeting = client.post("/api/meetings", json={"start_new": start_new}).json()
    return meeting
