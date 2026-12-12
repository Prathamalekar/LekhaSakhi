"""federation's tables: the community investment fund (CIF) a VO lends to its SHGs.

A CIF loan belongs to the VO that lends it (`group_id`) and names the SHG that borrows it
(`shg_id`); row-level security lets both see it. Its money is in the VO's own books (an asset
account `cif:<shg>`); the SHG records the same money in its books with its own "haan"
(loans.record_group_borrowing, institution VO, type cif).

    requested ──approve_cif: a proposal for the VO's office bearers──▶ approved (money out of the VO's bank)
              └─decline_cif, with a reason─▶ declined
    collect_cif: a payment read back, posted after the VO's "haan"; all repaid ─▶ closed
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now

REQUESTED, PROPOSED, ACTIVE, DECLINED, CLOSED = "requested", "proposed", "active", "declined", "closed"
PENDING, POSTED, CANCELLED = "pending", "posted", "cancelled"


class CifLoan(SQLModel, table=True):
    __tablename__ = "federation_cif"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="federation_cif_amount_positive"),
                      CheckConstraint("rate_bp_per_year >= 0", name="federation_cif_rate"))

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)   # the VO lending
    shg_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)     # the SHG borrowing
    amount: int = Field(sa_type=WholeRupees())
    period_months: int
    purpose: str = ""                       # the SHG's words, short
    rate_bp_per_year: int = 0               # set by the VO when it approves (basis points a year)
    status: str = REQUESTED                 # requested | proposed | active | declined | closed
    reason: str = ""                        # why the VO said no
    proposal_id: str | None = Field(default=None, foreign_key="proposal.id", max_length=ID_LENGTH)
    entry_id: str | None = Field(default=None, max_length=ID_LENGTH)   # the VO's posting when it lent
    disbursed_on: date | None = None
    requested_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    decided_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class CifPayment(SQLModel, table=True):
    """Money the SHG paid back, as the VO received it: read back, posted after the VO's "haan"."""
    __tablename__ = "federation_cif_payment"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("principal >= 0 AND interest >= 0 AND principal + interest > 0",
                                      name="federation_cif_payment_amount"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)   # the VO
    shg_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    cif_id: str = Field(foreign_key="federation_cif.id", index=True, max_length=ID_LENGTH)
    principal: int = Field(sa_type=WholeRupees())
    interest: int = Field(sa_type=WholeRupees())
    mode: str = "bank"                      # cash | bank: where the VO keeps it
    paid_on: date
    status: str = PENDING                   # pending | posted | cancelled
    entry_id: str | None = Field(default=None, max_length=ID_LENGTH)
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class LinkCode(SQLModel, table=True):
    """A one-time code a VO (or CLF) gives an SHG (or VO) so its people can link it from the app.

    Only the hash is kept. It works once, for LIFETIME, and every wrong code counts a try against every
    open code (as enrolment codes do). Row-level security: the VO's own rows; redeeming reads it with
    the system scope, after the SHG side's own rule passed.
    """
    __tablename__ = "federation_link_code"  # type: ignore[assignment]

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)   # the VO or CLF
    code_hash: str = Field(index=True)
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    tries: int = 0
    used_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    used_by_group: str | None = Field(default=None, max_length=ID_LENGTH)              # the group it linked
