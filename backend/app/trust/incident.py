"""`incident`: handling a security incident, from the moment it is noticed.

Opening one records what happened (without any member's data), when it was noticed, whether
personal data was or may have been affected, and which groups. The steps, and their deadlines
counted from the moment it was noticed, follow the rules in the spec:

- CERT-In: report within 6 hours (CERT-In directions of 28 April 2022).
- Personal data (DPDP Rules 2025, rule 7): tell the Data Protection Board and each affected
  member without delay, and send the Board the full report within 72 hours. "Without delay" has
  no fixed hour, so those two steps show 72 hours as the outer limit.

`incident_report` gives the steps still open, the overdue ones and drafts: a CERT-In report, a
Board report and the spoken notice for members. People send them; nothing is sent from here.
An incident is closed only when every step it needs is done.

The server's operator runs it, never the app:
    python -m app.trust.incident open --kind breach --summary "..." --personal-data [--detected-at ISO]
    python -m app.trust.incident list | show ID | done ID STEP [--note ...] | close ID
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..core.errors import ApiError, api_error, fail
from ..core.phrases import Line, say
from ..core.time import now
from .models import OPEN, Incident

KINDS = ("breach", "unauthorised_access", "loss", "outage", "other")
CLOSED = "closed"


@dataclass(frozen=True)
class Step:
    key: str
    what: str
    within: timedelta | None = None     # from the moment it was noticed
    personal_only: bool = False         # needed only when personal data was affected


STEPS = (
    Step("contain", "Contain it: close the hole, revoke the keys or tokens involved, keep the evidence and logs"),
    Step("cert_in", "Report to CERT-In (incident@cert-in.org.in) with the details CERT-In asks for",
         timedelta(hours=6)),
    Step("board_intimation", "Tell the Data Protection Board without delay: what happened, its nature, extent, timing, "
         "place and likely impact", timedelta(hours=72), personal_only=True),
    Step("members", "Tell each affected member without delay, in her language, by voice: what happened, what it may mean "
         "for her, what we did, what she can do, and whom to ask", timedelta(hours=72), personal_only=True),
    Step("board_report", "Send the Board the full report: facts, cause, what was done, who was told, and how "
         "it will not happen again", timedelta(hours=72), personal_only=True),
    Step("review", "Review it: what failed, and the changes that stop it happening again"),
)


def steps_for(incident: Incident) -> list[Step]:
    return [s for s in STEPS if incident.personal_data or not s.personal_only]


def _done(incident: Incident) -> dict[str, dict]:
    return {s["key"]: s for s in json.loads(incident.steps)}


def open_incident(session: Session, *, kind: str, summary: str, personal_data: bool, opened_by: str,
                  detected_at: datetime | None = None, groups: list[str] | None = None,
                  members_affected: int = 0) -> Incident:
    """`incident`: record it the moment it is known; the deadlines start from `detected_at`."""
    if kind not in KINDS:
        fail("incident_kind", "incident_kind_unknown", 422)
    clean = " ".join(summary.split())[:1000]
    if not clean:
        fail("incident_summary", "incident_summary_needed", 422)
    at = detected_at or now()
    if at.tzinfo is None:
        fail("incident_time", "incident_time_needs_zone", 422)
    row = Incident(kind=kind, summary=clean, detected_at=at, personal_data=personal_data,
                   groups=json.dumps(sorted(set(groups or []))), members_affected=max(0, members_affected),
                   opened_by=opened_by)
    session.add(row)
    session.flush()
    return row


def _get(session: Session, incident_id: str) -> Incident:
    row = session.get(Incident, incident_id)
    if row is None:
        raise api_error("incident_unknown", "incident_unknown", 404)
    return row


def mark_step(session: Session, incident_id: str, key: str, *, by: str, note: str = "") -> Incident:
    row = _get(session, incident_id)
    if row.status != OPEN:
        fail("incident_closed", "incident_closed", 409)
    if key not in {s.key for s in steps_for(row)}:
        fail("incident_step", "incident_step_unknown", 422)
    done = _done(row)
    done[key] = {"key": key, "done_at": now().isoformat(), "by": by, "note": " ".join(note.split())[:500]}
    row.steps = json.dumps([done[k] for k in done], sort_keys=True)
    session.add(row)
    session.flush()
    return row


def close_incident(session: Session, incident_id: str) -> Incident:
    row = _get(session, incident_id)
    if any(s.key not in _done(row) for s in steps_for(row)):
        fail("incident_steps_open", "incident_steps_open", 409)
    row.status, row.closed_at = CLOSED, now()
    session.add(row)
    session.flush()
    return row


@dataclass(frozen=True)
class StepState:
    key: str
    what: str
    due_at: datetime | None
    done_at: str | None
    overdue: bool


@dataclass(frozen=True)
class Report:
    incident: Incident
    steps: list[StepState]
    cert_in: str
    board: str | None
    member_notice: Line | None


def incident_report(session: Session, incident_id: str, at: datetime | None = None,
                    contact: str = "अपने समूह की बुककीपर") -> Report:
    """The steps with their deadlines, and the drafts people send."""
    row = _get(session, incident_id)
    at = at or now()
    done = _done(row)
    states = []
    for s in steps_for(row):
        due = row.detected_at + s.within if s.within else None
        finished = done.get(s.key, {}).get("done_at")
        states.append(StepState(s.key, s.what, due, finished, finished is None and due is not None and at > due))
    groups = json.loads(row.groups)
    facts = (f"Incident {row.id} ({row.kind}), noticed {row.detected_at.isoformat()}.\n"
             f"What happened: {row.summary}\n"
             f"Personal data affected: {'yes' if row.personal_data else 'no'}; groups affected: {len(groups)}; "
             f"members affected: {row.members_affected}.\n"
             f"Steps done: {', '.join(sorted(done)) or 'none yet'}.")
    cert_in = "CERT-In incident report (draft)\n" + facts + \
        "\nAttach: systems affected, logs (kept 180 days in India), indicators of compromise, contact person."
    board = ("Data Protection Board report (draft)\n" + facts + "\nAdd: the cause, the measures taken to contain "
             "it and limit harm, the findings about who did it, how members were told, and what will stop it "
             "happening again.") if row.personal_data else None
    notice = say("incident_member_notice", contact=Line(contact, contact)) if row.personal_data else None
    return Report(row, states, cert_in, board, notice)


# ---- The operator's command --------------------------------------------------------------------

def _print_report(report: Report) -> None:
    row = report.incident
    print(f"{row.id}  {row.kind}  {row.status}  noticed {row.detected_at.isoformat()}")
    for s in report.steps:
        mark = "done" if s.done_at else ("OVERDUE" if s.overdue else "open")
        due = f" due {s.due_at.isoformat()}" if s.due_at else ""
        print(f"  [{mark}] {s.key}:{due}  {s.what}")
    print("\n" + report.cert_in)
    if report.board:
        print("\n" + report.board)
    if report.member_notice:
        print("\nMember notice (spoken):\n" + report.member_notice.speak)


def main(argv: list[str] | None = None) -> int:
    from ..core.database import SYSTEM, make_engine, scoped_session
    from ..core.settings import get_settings

    parser = argparse.ArgumentParser(prog="python -m app.trust.incident", description="Handle a security incident.")
    sub = parser.add_subparsers(dest="command", required=True)
    o = sub.add_parser("open")
    o.add_argument("--kind", choices=KINDS, required=True)
    o.add_argument("--summary", required=True)
    o.add_argument("--personal-data", action="store_true")
    o.add_argument("--detected-at", help="when it was noticed, ISO 8601 with a zone (default: now)")
    o.add_argument("--groups", default="", help="comma-separated group ids")
    o.add_argument("--members", type=int, default=0)
    sub.add_parser("list")
    sh = sub.add_parser("show")
    sh.add_argument("id")
    sh.add_argument("--contact", default="अपने समूह की बुककीपर")
    d = sub.add_parser("done")
    d.add_argument("id")
    d.add_argument("step")
    d.add_argument("--note", default="")
    c = sub.add_parser("close")
    c.add_argument("id")
    args = parser.parse_args(argv)
    operator = f"operator:{getpass.getuser()}"

    engine = make_engine(get_settings().database_url)
    try:
        with scoped_session(engine, SYSTEM) as session:
            if args.command == "open":
                row = open_incident(session, kind=args.kind, summary=args.summary, personal_data=args.personal_data,
                                    opened_by=operator, detected_at=datetime.fromisoformat(args.detected_at)
                                    if args.detected_at else None,
                                    groups=[g for g in args.groups.split(",") if g.strip()], members_affected=args.members)
                session.commit()
                _print_report(incident_report(session, row.id))
            elif args.command == "list":
                for row in session.exec(select(Incident).order_by(Incident.detected_at.desc())).all():  # type: ignore[attr-defined]
                    print(f"{row.id}  {row.kind}  {row.status}  {row.detected_at.isoformat()}  {row.summary[:60]}")
            elif args.command == "show":
                _print_report(incident_report(session, args.id, contact=args.contact))
            elif args.command == "done":
                mark_step(session, args.id, args.step, by=operator, note=args.note)
                session.commit()
                _print_report(incident_report(session, args.id))
            else:
                close_incident(session, args.id)
                session.commit()
                print(f"{args.id} closed")
    except ApiError as exc:
        print(f"Refused: {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
