"""federation: the community investment fund a VO lends to its SHGs.

- federation_cif: an SHG's request, the VO's decision (a proposal or a reason) and the loan.
- federation_cif_payment: money the SHG paid back, as the VO received it (posted after its "haan").

Row-level security: a row belongs to the VO that lends (group_id) and the SHG that borrows
(shg_id); a person whose scope holds either may see it.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLES = ("federation_cif", "federation_cif_payment")


def _groups() -> list[sa.Column]:
    return [sa.Column("id", sa.String(ID), primary_key=True),
            sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
            sa.Column("shg_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False)]


def upgrade() -> None:
    op.create_table(
        "federation_cif", *_groups(),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("period_months", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
        sa.Column("rate_bp_per_year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("proposal_id", sa.String(ID), sa.ForeignKey("proposal.id"), nullable=True),
        sa.Column("entry_id", sa.String(ID), nullable=True),
        sa.Column("disbursed_on", sa.Date(), nullable=True),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="federation_cif_amount_positive"),
        sa.CheckConstraint("rate_bp_per_year >= 0", name="federation_cif_rate"))
    op.create_table(
        "federation_cif_payment", *_groups(),
        sa.Column("cif_id", sa.String(ID), sa.ForeignKey("federation_cif.id"), nullable=False),
        sa.Column("principal", sa.Integer(), nullable=False),
        sa.Column("interest", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("entry_id", sa.String(ID), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("principal >= 0 AND interest >= 0 AND principal + interest > 0",
                           name="federation_cif_payment_amount"))
    op.create_index("ix_federation_cif_payment_cif_id", "federation_cif_payment", ["cif_id"])
    rule = "app_scope_allows(group_id) OR app_scope_allows(shg_id)"
    for table in TABLES:
        op.create_index(f"ix_{table}_group_id", table, ["group_id"])
        op.create_index(f"ix_{table}_shg_id", table, ["shg_id"])
        op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {table} TO {APP_ROLE}")
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
