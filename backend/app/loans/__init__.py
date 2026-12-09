"""Loans (state 7): products, requests and appraisal, the group's decision, disbursement through
approvals, schedules, the repayment split and overdue, reschedule, close and write-off, and the
group's own loans (VO, CLF, bank; cash credit; subvention estimate; Micro Credit Plan).

Money stays in the ledger: one loan:<member> account per member, borrowing:<lender> per lender.
This module keeps which loan it belongs to and what falls due when (`app.loans.models`).
"""
