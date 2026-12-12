"""LokOS exports over HTTP: the cut-off workbook, one meeting's workbook and the profile sheets.

Each holds every member's name and money, so only the people who keep the books may download
one (bookkeeper, CRP and office bearers: "manage_people"), never a member for the whole group.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlmodel import Session

from ..identity import Person, current_person
from ..identity.roles import require
from ..integrations.lokos.export import (Export, lokos_export_cutoff, lokos_export_meeting,
                                        lokos_export_profiles)
from ..meetings.lifecycle import get_meeting
from .common import get_session, the_group

router = APIRouter()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FILE = {"response_class": Response, "responses": {200: {"content": {XLSX: {}}, "description": "A LokOS workbook"}}}


def _file(export: Export) -> Response:
    return Response(content=export.content, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{export.filename}"',
                             "Cache-Control": "no-store"})


@router.get("/lokos/cutoff.xlsx", **FILE)
def cutoff(on: date | None = None, session: Session = Depends(get_session),
           person: Person = Depends(current_person)) -> Response:
    """Members' savings by type and running loans, and the SHG's balances, at the end of `on` (today)."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    return _file(lokos_export_cutoff(session, group.id, on))


@router.get("/lokos/meetings/{meeting_id}.xlsx", **FILE)
def meeting(meeting_id: str, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> Response:
    row = get_meeting(session, meeting_id)
    require(session, person, "manage_people", row.group_id)
    return _file(lokos_export_meeting(session, row.id))


@router.get("/lokos/profiles.xlsx", **FILE)
def profiles(session: Session = Depends(get_session), person: Person = Depends(current_person)) -> Response:
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    return _file(lokos_export_profiles(session, group.id))
