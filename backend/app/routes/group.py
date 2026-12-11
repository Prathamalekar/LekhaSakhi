from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..models import Group, Member
from ..schemas import GroupIn, GroupOut, GroupTotalsOut, KhataOut
from ..identity import Person, current_person
from ..ledger.accounts import open_accounts
from ..ledger.opening import earnings_brought_forward, set_earnings_brought_forward
from ..ledger.positions import Position, group_totals, positions
from ..core.time import today
from ..registry.bylaws import bylaws_on, history, set_bylaws
from ..registry.shg_vo_clf import create_group, update_group
from .common import get_session, group_khata, member_out, rules_of, the_group

router = APIRouter()


def group_out(session: Session) -> GroupOut:
    group = the_group(session)
    members = session.exec(select(Member).where(Member.group_id == group.id).order_by(Member.id)).all()
    everyone = positions(session, group.id)
    rules = bylaws_on(session, group.id, today()).rules
    computed = rules_of(session, group)
    return GroupOut(id=group.id, name=group.name, savings_per_meeting=rules.compulsory_savings,
                    interest_rate_percent_per_month=rules.loan_interest_percent_per_month,
                    meeting_frequency=rules.meeting_frequency,
                    opening_earnings=earnings_brought_forward(session, group.id),
                    khata=_khata_out(session, group),
                    members=[member_out(session, m, group, everyone.get(m.id, Position()), computed) for m in members])


def _khata_out(session: Session, group) -> KhataOut:
    k = group_khata(session, group)
    return KhataOut(savings=k.savings, earnings=k.earnings, loans_out=k.loans_out, corpus=k.corpus, available=k.available)


@router.get("/group", response_model=GroupOut)
def get_group(session: Session = Depends(get_session)) -> GroupOut:
    """Group rules and members with balances. 404 no_group until the first group is created."""
    return group_out(session)


@router.get("/group/totals", response_model=GroupTotalsOut)
def totals(session: Session = Depends(get_session)) -> GroupTotalsOut:
    """The group's money with no names, for every member: savings, loans out, earnings, cash and bank."""
    group = the_group(session)
    t = group_totals(session, group.id)
    active = select(Member.id).where(Member.group_id == group.id, Member.status == "active")
    count = len(session.exec(active).all())
    return GroupTotalsOut(group_id=group.id, name=group.name, members=count, savings=t.savings,
                          loans_out=t.loans_out, earnings=t.earnings, cash=t.cash)


@router.post("/group", response_model=GroupOut)
def save_group(body: GroupIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> GroupOut:
    """First-run setup creates the group; later calls update its name and rules.
    Earnings from before the app go into the books as an opening entry."""
    group = session.exec(select(Group).where(Group.kind == "shg").order_by(Group.id)).first()
    values = body.model_dump(exclude_none=True)
    earnings = values.pop("opening_earnings", None)
    wanted = {"compulsory_savings": values["savings_per_meeting"],
              "loan_interest_percent_per_month": values["interest_rate_percent_per_month"],
              "meeting_frequency": values["meeting_frequency"]}
    if group is None:
        group = create_group(session, {"name": values["name"]}, created_by=person.id, require_complete=False)
    else:
        update_group(session, group, {"name": values["name"]}, changed_by=person.id, reason="setup")
    if not history(session, group.id):
        # A new group, or one the operator made in draft for its CRP (identity.enrolment): its first rules.
        set_bylaws(session, group.id, wanted, effective_from=today(), resolution="Samooh ke niyam (setup)",
                   set_by=person.id)
    else:
        current = bylaws_on(session, group.id, today()).rules
        if any(getattr(current, k) != v for k, v in wanted.items()):
            set_bylaws(session, group.id, {**asdict(current), **wanted}, effective_from=today(),
                       resolution="Samooh ke niyam badle (settings)", set_by=person.id)
    open_accounts(session, group.id)
    if earnings is not None:
        set_earnings_brought_forward(session, group.id, earnings, created_by=person.id)
    session.commit()
    return group_out(session)
