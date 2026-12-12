"""Linking an SHG to its VO from the app (federation.linking): the VO's people make a one-time code,
the SHG's people manager hears the read-back and links only after "haan"; wrong codes wear codes out;
nobody else can make or redeem one."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.core.database import SYSTEM, scoped_session
from app.core.time import now
from app.federation.models import LinkCode
from app.models import Group
from tests.federation.test_federation import Vo
from tests.identity.test_access import client, people  # noqa: F401  (the fixtures: real phones and roles)


@pytest.fixture
def unlinked(client):  # noqa: F811
    """A VO whose SHG is not under it yet (both active)."""
    vo = Vo(client)
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        shg, row = s.get(Group, vo.shg), s.get(Group, vo.id)
        shg.parent_id = None
        shg.status = row.status = "active"
        s.add_all([shg, row])
        s.commit()
    return vo


def parent_of(client, group_id: str) -> str | None:  # noqa: F811
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        return s.get(Group, group_id).parent_id


def make_code(client, vo) -> str:  # noqa: F811
    r = client.post(f"/api/federation/{vo.id}/link-codes", headers=vo.headers["president"])
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert len(code) == 8 and code.isdigit()
    assert " ".join(code) in r.json()["line"]["speak"] and code in r.json()["line"]["show"]
    return code


def test_the_shg_links_itself_after_its_haan_and_the_vo_then_sees_it(client, unlinked, people):  # noqa: F811
    vo, shg = unlinked, unlinked.shg
    code = make_code(client, vo)
    helper = people["headers"]["bookkeeper"]

    check = client.post(f"/api/groups/{shg}/federation-link/check", json={"code": code}, headers=helper)
    assert check.status_code == 200, check.text
    assert check.json()["result"] == "ready" and check.json()["parent_name"] == "Ujala Gram Sangathan"
    assert "Ujala Gram Sangathan" in check.json()["line"]["show"] and parent_of(client, shg) is None

    said = lambda words: client.post(f"/api/groups/{shg}/federation-link", json={"code": code, "said": words},  # noqa: E731
                                     headers=helper)
    assert said("pata nahi").json()["result"] == "unclear"
    assert said("nahi").json()["result"] == "dropped" and parent_of(client, shg) is None
    linked = said("haan")
    assert linked.status_code == 200 and linked.json()["result"] == "linked", linked.text
    assert parent_of(client, shg) == vo.id

    board = client.get(f"/api/federation/{vo.id}/dashboard", headers=vo.headers["president"]).json()
    assert [g["group_id"] for g in board["groups"]] == [shg]
    again = said("haan")
    assert again.status_code == 409 and again.json()["error"]["code"] == "federation_code_used"


def test_wrong_codes_wear_out_every_open_code(client, unlinked, people):  # noqa: F811
    code = make_code(client, unlinked)
    helper = people["headers"]["bookkeeper"]
    wrong = str((int(code) + 1) % 10 ** 8).zfill(8)
    for _ in range(5):
        r = client.post(f"/api/groups/{unlinked.shg}/federation-link/check", json={"code": wrong}, headers=helper)
        assert r.status_code == 401 and r.json()["error"]["code"] == "federation_code_wrong"
    r = client.post(f"/api/groups/{unlinked.shg}/federation-link/check", json={"code": code}, headers=helper)
    assert r.status_code == 403 and r.json()["error"]["code"] == "federation_code_locked"


def test_an_old_code_is_refused(client, unlinked, people):  # noqa: F811
    code = make_code(client, unlinked)
    with scoped_session(client.app.state.engine, SYSTEM) as s:
        for row in s.exec(LinkCode.__table__.select()).all():
            found = s.get(LinkCode, row.id)
            found.expires_at = now() - timedelta(minutes=1)
            s.add(found)
        s.commit()
    r = client.post(f"/api/groups/{unlinked.shg}/federation-link/check", json={"code": code},
                    headers=people["headers"]["bookkeeper"])
    assert r.status_code == 410 and r.json()["error"]["code"] == "federation_code_expired"


def test_only_each_side_s_people_may_make_or_redeem_a_code(client, unlinked, people):  # noqa: F811
    code = make_code(client, unlinked)
    member = client.post(f"/api/groups/{unlinked.shg}/federation-link/check", json={"code": code},
                         headers=people["headers"]["member"])
    assert member.status_code == 403
    shg_side = client.post(f"/api/federation/{unlinked.id}/link-codes", headers=people["headers"]["bookkeeper"])
    assert shg_side.status_code == 404           # the SHG's people cannot even see the VO before the link
    vo_side = client.post(f"/api/groups/{unlinked.shg}/federation-link/check", json={"code": code},
                          headers=unlinked.headers["president"])
    assert vo_side.status_code == 404            # nor the VO's people the SHG
    assert parent_of(client, unlinked.shg) is None
