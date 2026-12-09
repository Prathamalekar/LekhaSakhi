"""approvals: the bylaws version a proposal's requirement came from, and the member's own consent.

- proposal.bylaws_version: which version of the group's bylaws set the count (registry.bylaws_on).
- proposal.needs_consent: the member it is for must say "haan" herself before anyone signs.
- proposal.consent, consent_at: how and when she said it. These two may be filled in later, so
  they are left out of the "content never changes" trigger; bylaws_version and needs_consent are added to it.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"

FIXED = ("id", "group_id", "meeting_id", "kind", "payload", "payload_hash", "for_member_id", "requested_by",
         "required_count", "required_roles", "rules_version", "created_at", "expires_at")


def _trigger(columns: tuple[str, ...]) -> str:
    new = ", ".join(f"NEW.{c}" for c in columns)
    old = ", ".join(f"OLD.{c}" for c in columns)
    return f"""
        CREATE OR REPLACE FUNCTION proposal_fixed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF ({new}) IS DISTINCT FROM ({old}) THEN
                RAISE EXCEPTION 'a proposal''s content never changes';
            END IF;
            RETURN NEW;
        END $$
    """


def upgrade() -> None:
    op.add_column("proposal", sa.Column("bylaws_version", sa.Integer(), nullable=True))
    op.add_column("proposal", sa.Column("needs_consent", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("proposal", sa.Column("consent", sa.String(), nullable=False, server_default=""))
    op.add_column("proposal", sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(_trigger((*FIXED, "bylaws_version", "needs_consent")))
    op.execute(f"GRANT UPDATE (consent, consent_at) ON proposal TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE UPDATE (consent, consent_at) ON proposal FROM {APP_ROLE}")
    op.execute(_trigger(FIXED))
    for column in ("consent_at", "consent", "needs_consent", "bylaws_version"):
        op.drop_column("proposal", column)
