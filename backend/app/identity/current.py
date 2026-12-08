"""The sign-in skeleton: one dependency that says who is asking.

Every /api route except health depends on `current_person`, and the database session
dependency uses the same person to limit what the request can see (core.database.scope_for).
For now it always returns the local development user, who may see every group. The next
stage replaces it with passkey sign-in and device-bound tokens; the routes will not change.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    all_groups: bool = False             # True only for the development user and system jobs
    group_ids: tuple[str, ...] = ()      # the groups this person belongs to


DEV_PERSON = Person(id="dev-local", name="Local development user", all_groups=True)


def current_person(request: Request) -> Person:
    """The person making this request. Today: always the local development user."""
    person = DEV_PERSON
    request.state.person = person        # read by the audit middleware
    return person
