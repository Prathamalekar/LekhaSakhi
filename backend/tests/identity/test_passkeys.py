"""identity: office bearers, passkeys and signatures, checked with a software authenticator.

Quality row: a proposal cannot pass with a replayed challenge, a wrong hash, someone else's key
or a missing fingerprint check (the approvals tests cover too few signers and signing twice).
"""

from datetime import timedelta

import pytest
from sqlmodel import select

from app.core.database import SYSTEM, Scope, make_engine, scoped_session
from app.core.errors import ApiError
from app.core.hashing import canonical_json, sha256_hex
from app.core.settings import Settings
from app.core.time import now
from app.identity import DEV_PERSON, Person
from app.identity.models import Challenge, Passkey, PersonRecord
from app.identity.passkeys import (begin_passkey_registration, begin_signature, finish_passkey_registration,
                                   recheck_signature, verify_signature)
from app.identity.roles import (appoint_office_bearers, can, office_bearers, office_bearers_locked,
                                register_person, roles_of)
from app.models import Group, Member
from app.seed import seed_if_empty
from tests.authenticator import Authenticator

SETTINGS = Settings()
HASH = sha256_hex(canonical_json({"kind": "loan", "member": "Sunita", "amount": 2000}))
OTHER_HASH = sha256_hex(canonical_json({"kind": "loan", "member": "Sunita", "amount": 20000}))


@pytest.fixture
def engine(fresh_db):
    engine = make_engine(fresh_db)
    seed_if_empty(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def group(engine):
    """The demo group with Sunita, Kamla and Rekha as president, secretary and treasurer."""
    with scoped_session(engine, SYSTEM) as s:
        g = s.exec(select(Group)).one()
        members = {m.name_roman: m.id for m in s.exec(select(Member)).all()}
        obs = appoint_office_bearers(s, g.id, {"president": members["Sunita"], "secretary": members["Kamla"],
                                               "treasurer": members["Rekha"]}, granted_by=DEV_PERSON.id,
                                     resolution="Sabne haath uthaakar chuna")
        s.commit()
        return g.id, {ob.role: ob.person_id for ob in obs}


def _register(engine, person_id: str, phone: Authenticator) -> None:
    with scoped_session(engine, SYSTEM) as s:
        options = begin_passkey_registration(s, person_id, SETTINGS)
        s.commit()
    assert options["authenticatorSelection"]["userVerification"] == "required"
    with scoped_session(engine, SYSTEM) as s:
        finish_passkey_registration(s, person_id, phone.create(options), SETTINGS, device_label="Sunita's phone")
        s.commit()


def _sign(engine, person_id: str, phone: Authenticator, payload_hash: str = HASH, **get_kwargs):
    with scoped_session(engine, SYSTEM) as s:
        options = begin_signature(s, person_id, payload_hash, SETTINGS)
        s.commit()
    return options, phone.get(options, **get_kwargs)


def _verify(engine, assertion, expected_hash: str = HASH, person_id: str | None = None):
    with scoped_session(engine, SYSTEM) as s:
        try:
            return verify_signature(s, assertion, expected_hash, SETTINGS, person_id=person_id)
        finally:
            s.commit()         # a refused attempt still uses up its challenge


def _code(fn) -> str:
    with pytest.raises(ApiError) as caught:
        fn()
    return caught.value.code


# Office bearers and roles
def test_three_members_become_office_bearers(engine, group):
    group_id, people = group
    with scoped_session(engine, SYSTEM) as s:
        obs = office_bearers(s, group_id)
        assert [(ob.role, ob.name) for ob in obs] == [("president", "Sunita"), ("secretary", "Kamla"),
                                                     ("treasurer", "Rekha")]
        assert not office_bearers_locked(s, group_id)
        assert roles_of(s, people["president"], group_id) == {"president"}


def test_swapping_posts_keeps_the_same_people(engine, group):
    group_id, people = group
    with scoped_session(engine, SYSTEM) as s:
        members = {m.name_roman: m.id for m in s.exec(select(Member)).all()}
        obs = appoint_office_bearers(s, group_id, {"president": members["Kamla"], "secretary": members["Sunita"],
                                                   "treasurer": members["Rekha"]}, granted_by="dev-local")
        s.commit()
        assert {ob.role: ob.person_id for ob in obs} == {
            "president": people["secretary"], "secretary": people["president"], "treasurer": people["treasurer"]}
        assert len(s.exec(select(PersonRecord)).all()) == 3


def test_one_member_cannot_hold_two_posts(engine, group):
    group_id, _ = group
    with scoped_session(engine, SYSTEM) as s:
        sunita = s.exec(select(Member).where(Member.name_roman == "Sunita")).one().id
        rekha = s.exec(select(Member).where(Member.name_roman == "Rekha")).one().id
        assert _code(lambda: appoint_office_bearers(
            s, group_id, {"president": sunita, "secretary": sunita, "treasurer": rekha}, granted_by="x")) == "one_post_each"


def test_only_office_bearers_can_sign_and_the_development_user_never_can(engine, group):
    group_id, people = group
    with scoped_session(engine, SYSTEM) as s:
        stranger = register_person(s, "Bahar ki aurat")
        s.commit()
        president = Person(id=people["president"], name="Sunita", group_ids=(group_id,))
        assert can(s, president, "sign", group_id) and can(s, president, "run_meeting", group_id)
        assert not can(s, Person(id=stranger.id, name="x", group_ids=(group_id,)), "read_group", group_id)
        assert can(s, DEV_PERSON, "run_meeting", group_id) and not can(s, DEV_PERSON, "sign", group_id)


def test_a_person_is_visible_only_through_a_role_in_scope(engine, group):
    group_id, people = group
    with scoped_session(engine, Scope(group_ids=(group_id,))) as s:
        assert len(s.exec(select(PersonRecord)).all()) == 3
    with scoped_session(engine, Scope(group_ids=("SOMEWHERE-ELSE",))) as s:
        assert s.exec(select(PersonRecord)).all() == []
        assert s.get(PersonRecord, people["president"]) is None


# Passkeys
def test_registering_a_passkey_and_signing_exactly_what_she_heard(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    with scoped_session(engine, SYSTEM) as s:
        assert office_bearers_locked(s, group[0])
    options, assertion = _sign(engine, people["president"], phone)
    assert options["userVerification"] == "required"
    signed = _verify(engine, assertion)
    assert signed.person_id == people["president"] and signed.payload_hash == HASH
    with scoped_session(engine, SYSTEM) as s:
        key = s.exec(select(Passkey)).one()
    stored = dict(challenge=signed.challenge, authenticator_data=signed.authenticator_data,
                  client_data_json=signed.client_data_json, signature=signed.signature, rp_id="localhost")
    assert recheck_signature(key.public_key, payload_hash=HASH, **stored)
    assert not recheck_signature(key.public_key, payload_hash=OTHER_HASH, **stored)
    tampered = {**stored, "signature": stored["signature"][:-4] + "AAAA"}
    assert not recheck_signature(key.public_key, payload_hash=HASH, **tampered)


def test_the_same_passkey_cannot_be_registered_twice(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    with scoped_session(engine, SYSTEM) as s:
        options = begin_passkey_registration(s, people["president"], SETTINGS)
        s.commit()
    assert [c["id"] for c in options["excludeCredentials"]] == list(phone.credentials)


def test_a_replayed_signature_is_refused(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    _, assertion = _sign(engine, people["president"], phone)
    _verify(engine, assertion)
    assert _code(lambda: _verify(engine, assertion)) == "passkey_reused"


def test_a_signature_for_another_proposal_is_refused(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    _, assertion = _sign(engine, people["president"], phone, payload_hash=OTHER_HASH)
    assert _code(lambda: _verify(engine, assertion, expected_hash=HASH)) == "wrong_proposal"


def test_someone_elses_key_is_refused(engine, group):
    _, people = group
    sunita_phone, kamla_phone = Authenticator(), Authenticator()
    _register(engine, people["president"], sunita_phone)
    _register(engine, people["secretary"], kamla_phone)
    # Kamla's challenge, answered with Sunita's key
    with scoped_session(engine, SYSTEM) as s:
        options = begin_signature(s, people["secretary"], HASH, SETTINGS)
        s.commit()
    assertion = sunita_phone.get(options, credential_id=next(iter(sunita_phone.credentials)))
    assert _code(lambda: _verify(engine, assertion)) == "passkey_not_hers"


def test_a_missing_fingerprint_check_is_refused(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    phone.verified = False                     # the phone skipped the fingerprint
    _, assertion = _sign(engine, people["president"], phone)
    assert _code(lambda: _verify(engine, assertion)) == "passkey_failed"


def test_an_expired_challenge_is_refused(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    options, assertion = _sign(engine, people["president"], phone)
    with scoped_session(engine, SYSTEM) as s:
        row = s.exec(select(Challenge).where(Challenge.challenge == options["challenge"])).one()
        row.expires_at = now() - timedelta(seconds=1)
        s.add(row)
        s.commit()
    assert _code(lambda: _verify(engine, assertion)) == "passkey_expired"


def test_a_signature_from_another_website_is_refused(engine, group):
    _, people = group
    phone = Authenticator()
    _register(engine, people["president"], phone)
    phone.origin = "https://lekha-sakhi.example.evil"
    _, assertion = _sign(engine, people["president"], phone)
    assert _code(lambda: _verify(engine, assertion)) == "passkey_failed"


def test_signing_needs_a_passkey(engine, group):
    _, people = group
    with scoped_session(engine, SYSTEM) as s:
        with pytest.raises(ApiError) as caught:
            begin_signature(s, people["treasurer"], HASH, SETTINGS)
    assert caught.value.code == "no_passkey" and "Rekha" in caught.value.show
