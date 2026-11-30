from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..models import Group, Member
from ..schemas import GroupIn, GroupOut, KhataOut
from .common import get_session, group_khata, member_out, the_group

router = APIRouter()


def group_out(session: Session) -> GroupOut:
    group = the_group(session)
    members = session.exec(select(Member).where(Member.group_id == group.id).order_by(Member.id)).all()
    return GroupOut(id=group.id, name=group.name, savings_per_meeting=group.savings_per_meeting,
                    interest_rate_percent_per_month=group.interest_rate_percent_per_month,
                    meeting_frequency=group.meeting_frequency, opening_earnings=group.opening_earnings,
                    khata=_khata_out(session, group), members=[member_out(m, group) for m in members])


def _khata_out(session: Session, group) -> KhataOut:
    k = group_khata(session, group)
    return KhataOut(savings=k.savings, earnings=k.earnings, loans_out=k.loans_out, corpus=k.corpus, available=k.available)


@router.get("/group", response_model=GroupOut)
def get_group(session: Session = Depends(get_session)) -> GroupOut:
    """Group rules and members with balances. 404 no_group until the first group is created."""
    return group_out(session)


@router.post("/group", response_model=GroupOut)
def save_group(body: GroupIn, session: Session = Depends(get_session)) -> GroupOut:
    """First-run setup creates the group; later calls update its name and rules."""
    group = session.exec(select(Group)).first()
    values = body.model_dump(exclude_none=True)
    if group is None:
        group = Group(**values)
    else:
        for key, value in values.items():
            setattr(group, key, value)
    session.add(group)
    session.commit()
    return group_out(session)
