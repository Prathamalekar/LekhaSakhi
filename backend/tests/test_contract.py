"""S5, one API contract: /api/v1 with named, typed operations; the committed document and the
server agree; the legacy turn routes are marked deprecated; a write sent again under the same
Idempotency-Key gets its first answer back and never runs twice."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.contract import DOCUMENT, document
from app.core.database import SYSTEM, make_engine, scoped_session
from app.core.idempotency import IdempotentRequest, claim, finish, request_hash
from app.core.settings import Settings
from app.main import API_MODULES, create_app
from tests.helpers import WITH_CONSENT

# Responses that are not JSON objects of ours: WebAuthn's own options (passed to the platform as
# they are), file downloads, and sign-out (204, no body).
UNTYPED = {"people_passkey_options", "proposals_signature_options", "meetings_export_csv", "notes_export",
           "lokos_cutoff", "lokos_meeting", "lokos_profiles", "sign_in_sign_out",
           "reports_passbook_pdf", "reports_minutes_pdf", "reports_annual_accounts_pdf",
           "reports_monthly_pdf", "reports_audit_pack_pdf", "reports_linkage_pack_pdf",
           "livelihoods_aajeevika_export"}                                                   # files, not JSON


@pytest.fixture(scope="module")
def spec() -> dict:
    return create_app(Settings()).openapi()


def test_the_committed_document_is_what_the_server_says():
    assert DOCUMENT.read_text(encoding="utf-8") == document(), \
        "the API changed: run `cd backend && python -m app.contract`, then `cd frontend && npm run api:types`"


def _operations(spec: dict):
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            yield method.upper(), path, op


def test_every_operation_is_under_v1_and_named_module_function(spec):
    ops = list(_operations(spec))
    names = [op["operationId"] for _, _, op in ops]
    assert all(path.startswith("/api/v1/") for _, path, _ in ops)
    assert len(names) == len(set(names))
    modules = {m.__name__.rsplit(".", 1)[-1] for m in API_MODULES} | {"health", "sign_in"}
    assert all(name.split("_", 1)[0] in modules or name.startswith("sign_in_") for name in names), names


def _typed(schema: dict) -> bool:
    if "$ref" in schema:
        return True
    if "anyOf" in schema:
        return all(_typed(s) for s in schema["anyOf"] if s.get("type") != "null")
    if schema.get("type") == "array":
        return _typed(schema.get("items", {}))
    if schema.get("type") == "object":
        extra = schema.get("additionalProperties")
        return bool(schema.get("properties")) or (isinstance(extra, dict) and _typed(extra))
    return "type" in schema


def test_every_answer_has_a_type_the_app_can_generate(spec):
    loose = []
    for method, path, op in _operations(spec):
        ok = op["responses"].get("200") or op["responses"].get("201")
        schema = (ok or {}).get("content", {}).get("application/json", {}).get("schema")
        if op["operationId"] not in UNTYPED and (schema is None or not _typed(schema)):
            loose.append(f"{method} {path} ({op['operationId']})")
    assert loose == []


def test_the_legacy_turn_routes_are_deprecated(spec):
    deprecated = sorted(path for _, path, op in _operations(spec) if op.get("deprecated"))
    assert deprecated == ["/api/v1/transactions", "/api/v1/transactions/{transaction_id}/confirm",
                          "/api/v1/transactions/{transaction_id}/correct"]


@pytest.fixture
def client(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as c:
        yield c


def test_v1_and_the_web_apps_api_are_the_same_routes(client):
    assert client.get("/api/v1/group").json() == client.get("/api/group").json()
    assert client.get("/api/v1/me").json()["admin"] is True


# ---- Idempotency-Key ----------------------------------------------------------------------------

def _add(client, name: str, key: str | None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post("/api/v1/members", headers=headers, json={"name_roman": name, **WITH_CONSENT})


def test_a_retried_write_gets_its_first_answer_and_runs_once(client):
    before = len(client.get("/api/group").json()["members"])
    first = _add(client, "Champa", "event-01JABCDEFG")
    again = _add(client, "Champa", "event-01JABCDEFG")
    assert first.status_code == again.status_code == 200
    assert again.json() == first.json() and again.headers["idempotent-replayed"] == "true"
    assert "idempotent-replayed" not in first.headers
    assert len(client.get("/api/group").json()["members"]) == before + 1


def test_a_key_is_for_one_request_only(client):
    _add(client, "Champa", "event-01JABCDEFG")
    other = _add(client, "Lakshmi", "event-01JABCDEFG")
    assert (other.status_code, other.json()["error"]["code"]) == (422, "idempotency_key_reused")
    assert other.json()["error"]["speak"]
    bad = _add(client, "Lakshmi", "x")
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "idempotency_key_bad")
    without = [_add(client, "Kesarbai", None).status_code for _ in range(2)]
    assert without == [200, 409]                  # no key: a second identical add is the route's own refusal


def test_a_refused_answer_is_kept_too(client):
    first = _add(client, "", "event-01JEMPTYNAME")
    again = _add(client, "", "event-01JEMPTYNAME")
    assert first.status_code == again.status_code and first.status_code < 500
    assert again.headers["idempotent-replayed"] == "true"


def test_keys_belong_to_their_person_and_a_server_error_lets_the_retry_run(fresh_db):
    engine = make_engine(fresh_db)
    try:
        digest = request_hash("POST", "/api/v1/members", b"{}")
        mine = claim(engine, "person-a", "event-0000000001", "POST", "/api/v1/members", digest)
        assert mine.row_id
        busy = claim(engine, "person-a", "event-0000000001", "POST", "/api/v1/members", digest)
        assert busy.refuse and busy.refuse[1] == "idempotency_in_progress"
        theirs = claim(engine, "person-b", "event-0000000001", "POST", "/api/v1/members", digest)
        assert theirs.row_id and theirs.row_id != mine.row_id
        finish(engine, mine.row_id, 503, "application/json", b"{}")     # not kept: the retry runs again
        assert claim(engine, "person-a", "event-0000000001", "POST", "/api/v1/members", digest).row_id
        finish(engine, theirs.row_id, 200, "application/json", json.dumps({"ok": True}).encode())
        replay = claim(engine, "person-b", "event-0000000001", "POST", "/api/v1/members", digest).replay
        assert replay and (replay.status, json.loads(replay.body)) == (200, {"ok": True})
        with scoped_session(engine, SYSTEM) as session:
            assert len(session.exec(select(IdempotentRequest)).all()) == 2
    finally:
        engine.dispose()
