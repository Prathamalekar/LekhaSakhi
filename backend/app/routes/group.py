from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..models import Member
from ..schemas import GroupOut
from .common import get_session, member_out, the_group

router = APIRouter()


def group_out(session: Session) -> GroupOut:
    group = the_group(session)
    members = session.exec(select(Member).where(Member.group_id == group.id).order_by(Member.id)).all()
    return GroupOut(id=group.id, name=group.name, savings_per_meeting=group.savings_per_meeting,
                    interest_rate_percent_per_month=group.interest_rate_percent_per_month,
                    meeting_frequency=group.meeting_frequency,
                    members=[member_out(m, group) for m in members])


@router.get("/group", response_model=GroupOut)
def get_group(session: Session = Depends(get_session)) -> GroupOut:
    """Group rules and members with balances, for the member grid."""
    return group_out(session)
