"""reports, part two: the bank grading scorecard, the month's report, the audit pack and the bank
linkage pack. Each figure comes from the books; the scorecard is an estimate."""

from __future__ import annotations

from datetime import date

import pytest
from sqlmodel import select

from app.core.database import SYSTEM, scoped_session
from app.registry.models import Group
from app.reports.annual import financial_year
from app.reports.audit import audit_html, audit_pack
from app.reports.linkage import linkage_html, linkage_pack
from app.reports.monthly import month_of, monthly_html, monthly_report
from app.reports.render import pdf_ready
from app.reports.scorecard import grading_scorecard
from tests.reports.test_reports import a_meeting, c  # noqa: F401  (the client fixture)


def _group(s) -> Group:
    return s.exec(select(Group).where(Group.kind == "shg")).first()


def test_the_scorecard_scores_each_item_from_the_books_and_says_what_to_fix(c):
    a_meeting(c)
    r = c.get("/api/reports/scorecard")
    assert r.status_code == 200, r.text
    facts = r.json()["facts"]
    items = {i["name"]: i for i in facts["items"]}
    assert set(items) == {"size", "meetings", "attendance", "savings", "lending", "repayment", "books", "age",
                          "bank_account"}
    assert facts["out_of"] == 100 and facts["points"] == sum(i["points"] for i in items.values()) and facts["estimate"]
    assert facts["grade"] in ("A", "B", "C")
    for item in items.values():
        assert item["points"] in (0, item["out_of"] // 2, item["out_of"])
        assert (item["status"] == "good") == (item["points"] == item["out_of"])
    line = r.json()["line"]
    assert "ग्रेड" in line["speak"] and f"{facts['points']} ank" in line["show"]

    with scoped_session(c.app.state.engine, SYSTEM) as s:
        card = grading_scorecard(s, _group(s), date.today())
    if card.to_fix:
        worst = card.to_fix[0]
        assert all(worst.points - worst.out_of <= i.points - i.out_of for i in card.to_fix)


def test_the_months_report_uses_the_books_own_totals(c):
    meeting_id, _ = a_meeting(c)
    today = date.today()
    start, end = month_of(today.strftime("%Y-%m"), today)
    assert (start.day, end.month) == (1, today.month)
    assert month_of(None, date(2027, 1, 15)) == (date(2026, 12, 1), date(2026, 12, 31))
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group = _group(s)
        report = monthly_report(s, group.id, start, end, group_name=group.name)
        html = monthly_html(report)
    assert report.money.ties and report.meetings == 1 and report.money.total_receipts >= 710
    assert report.loans_out >= 0 and report.members > 0
    assert "Mahine ki report" in html and "Hisaab milta hai: haan" in html

    r = c.get("/api/reports/monthly", params={"month": today.strftime("%Y-%m")})
    assert r.status_code == 200, r.text
    assert r.json()["facts"]["received"] == report.money.total_receipts
    assert "बैठकें" in r.json()["line"]["speak"]
    for bad in ("2026-13", "soon", f"{today.year + 1}-01"):
        got = c.get("/api/reports/monthly", params={"month": bad})
        assert (got.status_code, got.json()["error"]["code"]) == (422, "bad_period"), bad


def test_the_audit_pack_has_the_check_the_trial_balance_the_seals_and_every_account(c):
    a_meeting(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group = _group(s)
        start, end = financial_year(date.today())
        pack = audit_pack(s, group.id, start, end, group_name="Jai <Maa>", rp_id="localhost")
        html = audit_html(pack)
    assert pack.trial.balanced and pack.check.entries >= 2
    assert any(lg.rows for lg in pack.ledgers)
    assert "Audit ke kaagaz" in html and "Trial balance" in html and "Jai &lt;Maa&gt;" in html
    assert "Sudhaar ka record" in html and "Har khaate ka len-den" in html and html.count("<html") == 1


def test_the_linkage_pack_has_the_resolution_the_plan_the_scorecard_and_names_without_balances(c):
    a_meeting(c)
    with scoped_session(c.app.state.engine, SYSTEM) as s:
        group = _group(s)
        pack = linkage_pack(s, group, date.today(), amount=250000)
        html = linkage_html(pack)
        likely = linkage_pack(s, group, date.today())
    assert pack.amount == 250000 and likely.amount >= 150000
    assert "Prastaav (resolution)" in html and "₹2,50,000" in html and "Micro Credit Plan" in html
    assert "Grading ka andaaz" in html and "Sunita" in html
    sunita_row = html.split("Sunita", 1)[1].split("</tr>", 1)[0]
    assert "₹" not in sunita_row                     # the member list has no balances
    bad = c.get("/api/reports/linkage-pack.pdf", params={"amount": 0})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "bad_amount")


@pytest.mark.parametrize("path", ["/api/reports/monthly.pdf", "/api/reports/audit-pack.pdf",
                                  "/api/reports/linkage-pack.pdf"])
def test_each_new_report_is_a_pdf_or_says_pdfs_are_not_on(c, path):
    a_meeting(c)
    r = c.get(path)
    if pdf_ready():
        assert r.status_code == 200, r.text
        assert r.content.startswith(b"%PDF")
    else:
        assert (r.status_code, r.json()["error"]["code"]) == (503, "pdf_not_running")
