"""Signing in on a bound phone (identity.sessions). These routes need no token: they make one.

The phone asks for a challenge, signs it with its device key, and gets an access token
(15 minutes) and a refresh token (30 days, usable only with a fresh proof from the same phone).
"""

from collections.abc import Iterator

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from ..core.database import SYSTEM, scoped_session
from ..identity.current import Person, bearer_token
from ..identity.devices import CHALLENGE_SECONDS, begin_device_proof
from ..identity.schemas import DeviceChallengeIn, DeviceChallengeOut, RefreshIn, SessionIn, TokensOut
from ..identity.sessions import Tokens, end_session, issue_session, refresh_session
from ..core.errors import fail

router = APIRouter()


def system_session(request: Request) -> Iterator[Session]:
    """Sign-in runs before anyone is known, so it looks up the phone with the system scope."""
    with scoped_session(request.app.state.engine, SYSTEM) as session:
        yield session


def _out(request: Request, tokens: Tokens) -> TokensOut:
    request.state.person = Person(id=tokens.person_id, name="")      # the audit row's actor
    return TokensOut(**tokens.__dict__)


@router.post("/sessions/challenge", response_model=DeviceChallengeOut)
def challenge(body: DeviceChallengeIn, session: Session = Depends(system_session)) -> DeviceChallengeOut:
    out = DeviceChallengeOut(challenge=begin_device_proof(session, body.device_id), expires_in=CHALLENGE_SECONDS)
    session.commit()
    return out


@router.post("/sessions", response_model=TokensOut)
def sign_in(body: SessionIn, request: Request, session: Session = Depends(system_session)) -> TokensOut:
    try:
        tokens = issue_session(session, body.device_id, body.challenge, body.signature)
    finally:
        session.commit()             # a used challenge stays used, even when the proof fails
    return _out(request, tokens)


@router.post("/sessions/refresh", response_model=TokensOut)
def refresh(body: RefreshIn, request: Request, session: Session = Depends(system_session)) -> TokensOut:
    try:
        tokens = refresh_session(session, body.refresh_token, body.challenge, body.signature)
    finally:
        session.commit()             # a reused refresh token's family stays ended
    return _out(request, tokens)


@router.post("/sessions/end", status_code=204)
def sign_out(request: Request, session: Session = Depends(system_session)) -> None:
    token = bearer_token(request)
    if token is None:
        fail("sign_in_needed", "sign_in_needed", 401)
    end_session(session, token)
    session.commit()
