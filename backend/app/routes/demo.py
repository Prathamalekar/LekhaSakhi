from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from ..schemas import GroupOut
from ..seed import reset_demo
from .group import group_out

router = APIRouter()


@router.post("/demo/reset", response_model=GroupOut)
def reset(request: Request) -> GroupOut:
    """The "Reset demo" button: wipe everything, history included, and reload the seed."""
    engine = request.app.state.engine
    reset_demo(engine)
    with Session(engine) as session:
        return group_out(session)
