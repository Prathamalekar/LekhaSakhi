from fastapi import APIRouter, Request

from ..core.database import SYSTEM, scoped_session
from ..schemas import GroupOut, ResetIn
from ..seed import reset_demo
from .group import group_out

router = APIRouter()


@router.post("/demo/reset", response_model=GroupOut | None)
def reset(request: Request, body: ResetIn | None = None) -> GroupOut | None:
    """Wipe everything, history included. Reload the demo group, or (with_demo: false) start empty."""
    with_demo = body.with_demo if body else True
    engine = request.app.state.engine
    reset_demo(engine, with_demo=with_demo)
    if not with_demo:
        return None
    with scoped_session(engine, SYSTEM) as session:
        return group_out(session)
