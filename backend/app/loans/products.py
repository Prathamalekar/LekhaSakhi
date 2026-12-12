"""`list_products`: the loans a member can take, and the group's own loans, with their terms.

The group's internal loan takes its rate, longest period, interest method, moratorium and
frequency (the meeting's) from the bylaws in force on the day. A VO or CIF loan, a bank term loan
and a cash credit take theirs from the lender, as recorded (`record_group_borrowing`).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlmodel import Session

from ..registry.bylaws import bylaws_on
from .group_loans import CASH_CREDIT, active_group_loans

KIND_OF_TYPE = {"cif": "vo_cif", "rf": "vo_rf", "term": "bank_term", CASH_CREDIT: "cash_credit", "other": "other"}


def list_products(session: Session, group_id: str, day: date) -> list[dict[str, Any]]:
    rules = bylaws_on(session, group_id, day).rules
    products: list[dict[str, Any]] = [{
        "product": "internal", "lender": "group", "for": "members",
        "rate": {"percent_per_month": rules.loan_interest_percent_per_month},
        "longest_months": rules.loan_period_months, "interest_method": rules.loan_interest_method,
        "frequency": rules.meeting_frequency, "moratorium_months": rules.loan_moratorium_months,
        "max_loan": rules.max_loan or None, "multiple_of_savings": rules.loan_multiple_of_savings or None,
        "source": "bylaws"}]
    for row in active_group_loans(session, group_id):
        products.append({
            "product": KIND_OF_TYPE[row.loan_type], "lender": row.institution, "lender_name": row.lender_name, "for": "group",
            "group_loan_id": row.id, "rate": {"bp_per_year": row.rate_bp_per_year},
            "longest_months": row.period_months, "interest_method": row.method, "frequency": row.frequency,
            "moratorium_months": row.moratorium_months, "source": "lender"})
    return products
