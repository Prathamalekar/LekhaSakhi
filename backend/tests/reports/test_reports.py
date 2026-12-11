"""reports: her passbook (spoken summary and PDF), a meeting's minutes and the year-end accounts.
The PDFs need Pango (the Docker image has it); without it the routes say the service is not on."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.core.settings import Settings
from app.main import create_app
from app.models import Meeting, Member
from app.registry.models import Group
from app.reports.annual import annual_accounts, annual_html, financial_year
from app.reports.layout import table
from app.reports.minutes import meeting_minutes, minutes_html
from app.reports.passbook import member_passbook, passbook_html
from app.reports.render import pdf_ready
from tests.helpers import member_ids, start_meeting


@pytest.fixture
def c(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))) as client:
        yield client


def a_meeting(c) -> tuple[str, dict[str, str]]:
    ids = member_ids(c)
    meeting = start_meeting(c)
    c.put(f"/api/meetings/{meeting['id']}/attendance", json={"present_member_ids": [ids["Sunita"], ids["Meena"]]})
    for name, amounts in (("Sunita", {"savings": 100, "repayment": 500}), ("Meena", {"savings": 100, "fine": 10})):
        tx = c.post("/api/transactions", json={"meeting_id": meeting["id"], "member_id": ids[name], **amounts}).json()
        assert c.post(f"/api/transactions/{tx['id']}/confirm").status_code == 200
    return meeting["id"], ids


def test_a_table_escapes_every_value():
    html = table(["Naam"], [["<script>x</script>"]])
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_the_financial_year_runs_april_to_march():
    assert financial_year(date(2026, 12, 11)) == (date(2026, 4, 1), date(2027, 3, 31))
    assert financial_year(date(2027, 2, 1)) == (date(2026, 4, 1), date(2027, 3, 31))


def test_her_passbook_says_her_totals_and_lists_each_entry(c):
    _, ids = a_meeting(c)
    group = {m["name_roman"]: m for m in c.get("/api/group").json()["members"]}
    r = c.get(f"/api/members/{ids['Sunita']}/passbook")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["savings"], body["loan"]) == (group["Sunita"]["savings_total"], group["Sunita"]["loan_principal"])
    assert (body["interest_paid"], body["fines_paid"]) == (50, 0)
    assert body["line"]["speak"].startswith("सुनीता जी,") and "ब्याज पचास रुपये" in body["line"]["speak"]
    assert c.get(f"/api/members/{ids['Meena']}/passbook").json()["fines_paid"] == 10
    bad = c.get(f"/api/members/{ids['Meena']}/passbook", params={"start": "2026-12-11", "end": "2026-01-01"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "bad_period")

    engine = c.app.state.engine
    with scoped_session(engine, SYSTEM) as s:
        sunita = s.get(Member, ids["Sunita"])
        book = member_passbook(s, sunita, date(2026, 1, 1), date.today(), group_name="Jai Maa <Durga>")
        html = passbook_html(book)
    assert "Paasbook: Sunita" in html and "Jai Maa &lt;Durga&gt;" in html and "Meeting turn" in html
    assert [a.closing for a in book.accounts if a.code.startswith("loan:")] == [book.loan]
    assert f"entry {book.chain[0]} tak ka hash" in html and book.chain[1] in html


def test_the_minutes_show_who_came_what_they_paid_and_who_signed(c):
    meeting_id, _ = a_meeting(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        minutes = meeting_minutes(s, s.get(Meeting, meeting_id), group_name="Jai Maa Durga SHG")
        html = minutes_html(minutes)
    sunita = next(m for m in minutes.members if m.name == "Sunita")
    assert (sunita.present, sunita.savings, sunita.repayment) == (True, 100, 500)
    opening = next(d for d in minutes.decisions if d.kind == "meeting_open")
    assert len(opening.signatures) == 3 and {s[2] for s in opening.signatures} == {"approve"}
    assert "Baithak kholi" in html and "Haazir" in html and "₹710" in html and "abhi seal nahi" in html


def test_the_year_end_accounts_tie_and_balance(c):
    a_meeting(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group = s.exec(select(Group).where(Group.kind == "shg")).first()
        start, end = financial_year(date.today())
        accounts = annual_accounts(s, group.id, start, end, group_name=group.name)
        html = annual_html(accounts)
    assert accounts.receipts.ties and accounts.balance.balanced
    assert "Receipts aur payments milte hain: haan" in html and "Balance sheet barabar: haan" in html


@pytest.mark.parametrize("path", ["/api/members/{member}/passbook.pdf", "/api/meetings/{meeting}/minutes.pdf",
                                  "/api/reports/annual-accounts.pdf"])
def test_each_report_is_a_pdf_or_says_pdfs_are_not_on(c, path):
    meeting_id, ids = a_meeting(c)
    r = c.get(path.format(member=ids["Sunita"], meeting=meeting_id))
    if pdf_ready():
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
        assert r.headers["content-disposition"].startswith("attachment; filename=")
    else:
        assert (r.status_code, r.json()["error"]["code"]) == (503, "pdf_not_running")
