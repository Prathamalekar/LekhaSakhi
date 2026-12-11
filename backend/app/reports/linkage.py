"""`linkage_pack`: the papers for a bank loan in one PDF: the group's profile, a resolution to borrow
for the office bearers to sign, the Micro Credit Plan, the last year's statements, the grading
scorecard and the member list (names and dates, never balances)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.time import INDIA_TZ, now, zone
from ..identity.models import Role
from ..ledger.seals import chain_head
from ..ledger.statements import BalanceSheet, ReceiptsAndPayments, balance_sheet, receipts_and_payments
from ..loans.requests import credit_plan
from ..models import Group, Member
from ..planner.readiness import loan_readiness
from ..registry.bank_accounts import AccountView, accounts_of, view
from ..registry.members import members_of
from .layout import day, esc, money, page, section, table
from .scorecard import Scorecard, grading_scorecard, scorecard_rows

SIGNERS = ("president", "secretary", "treasurer")
POST = {"president": "Adhyaksh", "secretary": "Sachiv", "treasurer": "Koshadhyaksh"}


@dataclass(frozen=True)
class LinkagePack:
    group: Group
    on: date
    amount: int                     # the loan asked for: hers if named, else the likely one
    dose: int
    bank: AccountView | None
    signers: list[tuple[str, str]]  # (post, name)
    plan: dict[str, Any]
    money: ReceiptsAndPayments
    balance: BalanceSheet
    scorecard: Scorecard
    members: list[Member]
    chain: tuple[int, str]
    tz: str = INDIA_TZ


def _signers(session: Session, group_id: str) -> list[tuple[str, str]]:
    signing = Role.role.in_(SIGNERS)       # type: ignore[attr-defined]
    serving = Role.ended_at.is_(None)       # type: ignore[union-attr]
    roles = session.exec(select(Role).where(Role.group_id == group_id, signing, serving)).all()
    out = []
    for post in SIGNERS:
        member = next((session.get(Member, r.member_id) for r in roles if r.role == post and r.member_id), None)
        out.append((POST[post], member.name_roman if member else ""))
    return out


def linkage_pack(session: Session, group: Group, day_: date, *, amount: int | None = None,
                 tz: str = INDIA_TZ) -> LinkagePack:
    ready = loan_readiness(session, group, day_, amount)
    accounts = accounts_of(session, group.id)
    primary = next((a for a in accounts if a.is_primary), accounts[0] if accounts else None)
    active = [m for m in members_of(session, group.id) if m.left_on is None and m.status == "active"]
    year_ago = day_ - timedelta(days=365)
    return LinkagePack(group, day_, amount or ready.likely, ready.dose, view(primary) if primary else None,
                       _signers(session, group.id), credit_plan(session, group.id, today=day_),
                       receipts_and_payments(session, group.id, year_ago, day_, tz),
                       balance_sheet(session, group.id, day_, tz),
                       grading_scorecard(session, group, day_), sorted(active, key=lambda m: m.name_roman),
                       chain_head(session, group.id), tz)


def linkage_html(p: LinkagePack) -> str:
    g = p.group
    bank = (f"{p.bank.bank_name}, {p.bank.branch} · IFSC {p.bank.ifsc} · khaata {p.bank.masked_number}"
            if p.bank else "abhi nahi jodi")
    profile = table(["", ""], [["Samooh", g.name], ["LokOS code", g.lokos_code or ""], ["Bana", day(g.formation_date)],
                               ["Pata", g.address], ["Bank khaata", bank], ["Sadasya", len(p.members)],
                               ["Bank loan ki baari", p.dose]])
    names = ", ".join(f"{post} {name}" for post, name in p.signers if name)
    resolution = (f"<p>Aaj {esc(day(p.on))} ko samooh <b>{esc(g.name)}</b> ki baithak mein sab sadasyon ki "
                  f"maujoodgi mein tay hua ki samooh bank se <b>{esc(money(p.amount))}</b> ka loan lega, Micro Credit "
                  f"Plan ke hisaab se sadasyon ko dene ke liye, aur loan ke kaagazon par dastakhat ke liye "
                  f"{esc(names or 'office bearers')} ko adhikaar deta hai.</p>"
                  + table(["Pad", "Naam", "Dastakhat"], [[post, name, ""] for post, name in p.signers]))
    plan = p.plan
    plan_rows = table(["Sadasya", "Kis liye", "Rakam", "Mahine"],
                      [[r["name"], r["purpose"], money(r["amount"]), r["period_months"]] for r in plan["rows"]],
                      numeric=(2,), total=["Kul", "", money(plan["total"]), ""])
    plan_rows += table(["", "Rakam"], [["Samooh ke paas abhi", money(plan["fund_available"])],
                                       ["Bank se chahiye", money(plan["gap"])]], numeric=(1,))
    rp, bs = p.money, p.balance
    statements = table(["Pichhle saal", "Rakam"], [["Shuru mein nakad aur bank", money(rp.opening)],
                                                   ["Aaya", money(rp.total_receipts)],
                                                   ["Gaya", money(rp.total_payments)],
                                                   ["Aakhir mein nakad aur bank", money(rp.closing)]], numeric=(1,))
    statements += table(["Paas mein (assets)", "Rakam"], [[x.name, money(x.amount)] for x in bs.assets], numeric=(1,),
                        total=["Kul", money(bs.total_assets)])
    statements += table(["Dena aur poonji", "Rakam"], [[x.name, money(x.amount)] for x in bs.liabilities + bs.equity],
                        numeric=(1,), total=["Kul", money(bs.total_liabilities + bs.total_equity)])
    card = p.scorecard
    scorecard = (f"<p><b>Andaaz: {esc(card.grade)} grade, {card.points} / {card.out_of} ank</b> (bank apne form se "
                 f"grade karega)</p>" + table(["Baat", "Abhi", "Ank", "Kya karein"], scorecard_rows(card)))
    members = table(["#", "Naam", "Pati / pita", "Kab se"],
                    [[i, m.name_roman, m.relation_name, day(m.joined_on)] for i, m in enumerate(p.members, start=1)])
    body = (section("Samooh", profile) + section("Prastaav (resolution)", resolution)
            + section("Micro Credit Plan", plan_rows) + section("Hisaab", statements)
            + section("Grading ka andaaz", scorecard) + section("Sadasya", members))
    return page(title="Bank loan ke kaagaz", group=g.name, subtitle=f"{day(p.on)} tak", body=body, chain=p.chain,
                made=now().astimezone(zone(p.tz)))
