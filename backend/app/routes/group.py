from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..models import Group, Member
from ..schemas import GroupIn, GroupOut
from .common import get_session, member_out, the_group

router = APIRouter()


def group_out(session: Session) -> GroupOut:
    group = the_group(session)
    members = session.exec(select(Member).where(Member.group_id == group.id).order_by(Member.id)).all()
    return GroupOut(id=group.id, name=group.name, savings_per_meeting=group.savings_per_meeting,
                    interest_rate_percent_per_month=group.interest_rate_percent_per_month,
                    meeting_frequency=group.meeting_frequency, fund_balance=group.fund_balance,
                    members=[member_out(m, group) for m in members])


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
