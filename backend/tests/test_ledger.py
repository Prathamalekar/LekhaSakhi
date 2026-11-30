"""The money rules (ledger/engine.py, ledger/reconcile.py), starting with the guide's worked examples."""

import pytest

from app.language.amounts import parse_amounts
from app.language.intents import cash_count, one_amount, which_field, yes_no
from app.language.speak_numbers import read_back, say
from app.ledger.engine import (
    CONFIRMED, CORRECTED, INTEREST, PENDING, PRINCIPAL, SAVINGS, Balance, Entry, GroupRules,
    Payment, apply_confirmed, confirm, correct, interest_due, plan_entries, split_repayment,
    unusual_reasons,
)
from app.ledger.reconcile import check_cash

RULES = GroupRules(savings_per_meeting=100, interest_rate_percent_per_month=1)
SUNITA = Balance(savings_total=2400, loan_principal=5000)
REKHA = Balance(savings_total=2400, loan_principal=0)
MEENA = Balance(savings_total=2200, loan_principal=3000)


def _payment(text: str) -> Payment:
    r = parse_amounts(text)
    assert r.kind == "clear", r
    return Payment(**r.amounts())


def _by_type(entries, status=None):
    return {e.type: e.amount for e in entries if status is None or e.status == status}


# ---- Worked examples from the guide -------------------------------------------------

def test_worked_example_sunita_pays():
    payment = _payment("Sau bachat, paanch sau kisht")
    entries = plan_entries(payment, SUNITA, RULES, member_id=1)
    assert _by_type(entries) == {SAVINGS: 100, INTEREST: 50, PRINCIPAL: 450}
    assert all(e.status == PENDING for e in entries)          # nothing saved before "haan"
    assert read_back(("सुनीता", "Sunita"), payment.savings, payment.repayment).speak == (
        "सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?")

    assert yes_no("haan") == "yes"
    after = apply_confirmed(SUNITA, confirm(entries))
    assert after == Balance(savings_total=2500, loan_principal=4550)


def test_worked_example_meena_pays():
    payment = _payment("Bachat sau, kisht dedh sau")
    entries = plan_entries(payment, MEENA, RULES, member_id=3)
    assert _by_type(entries) == {SAVINGS: 100, INTEREST: 30, PRINCIPAL: 120}
    after = apply_confirmed(MEENA, confirm(entries))
    assert after == Balance(savings_total=2300, loan_principal=2880)


def test_worked_example_correction():
    entries = plan_entries(_payment("Sau bachat, paanch sau kisht"), SUNITA, RULES, member_id=1)
    assert yes_no("nahi") == "no"
    field = which_field("kisht")
    new_amount = one_amount("chaar sau")
    assert (field, new_amount) == ("repayment", 400)

    entries = correct(entries, field, new_amount, SUNITA, RULES, member_id=1)
    # The ₹500 repayment (₹50 interest + ₹450 principal) stays in history as corrected.
    assert _by_type(entries, CORRECTED) == {INTEREST: 50, PRINCIPAL: 450}
    assert _by_type(entries, PENDING) == {SAVINGS: 100, INTEREST: 50, PRINCIPAL: 350}

    confirmed = confirm(entries)
    newly = [e for e in confirmed if e.status == CONFIRMED]
    assert sum(e.amount for e in newly if e.field == "repayment") == 400
    assert apply_confirmed(SUNITA, newly) == Balance(savings_total=2500, loan_principal=4650)


def test_worked_example_cash_short():
    entries = confirm(
        plan_entries(Payment(savings=100, repayment=500), SUNITA, RULES, member_id=1)
        + plan_entries(Payment(savings=100), REKHA, RULES, member_id=2)
        + plan_entries(Payment(savings=100, repayment=150), MEENA, RULES, member_id=3))
    counted = cash_count("aath sau pachaas")
    result = check_cash(entries, counted)
    assert (result.expected, result.counted, result.difference, result.matches) == (950, 850, 100, False)
    line = say("cash_differs", expected=result.expected, counted=result.counted,
               difference=abs(result.difference))
    assert line.speak == "नौ सौ पचास होना चाहिए, आपने आठ सौ पचास बताया। अंतर सौ रुपये।"


# ---- The money rules one by one --------------------------------------------------------

def test_interest_rounds_to_nearest_rupee():
    assert interest_due(5000, 1) == 50
    assert interest_due(2550, 1) == 26   # 25.5 rounds half up
    assert interest_due(2549, 1) == 25
    assert interest_due(0, 1) == 0


def test_repayment_smaller_than_interest_is_all_interest():
    split = split_repayment(30, principal=5000, rate_percent=1)
    assert (split.interest, split.principal, split.shortfall) == (30, 0, 20)


def test_principal_never_goes_below_zero():
    split = split_repayment(1000, principal=500, rate_percent=1)
    assert (split.interest, split.principal, split.excess) == (5, 500, 495)


def test_pending_entries_do_not_count_toward_cash():
    entries = plan_entries(Payment(savings=100), REKHA, RULES, member_id=2)
    assert check_cash(entries, 0).matches


def test_recheck_lists_members_with_corrections():
    entries = plan_entries(Payment(savings=100, repayment=500), SUNITA, RULES, member_id=1)
    entries = confirm(correct(entries, "repayment", 400, SUNITA, RULES, member_id=1))
    result = check_cash(entries, 400)
    assert result.recheck_member_ids == [1]
    assert check_cash(entries, 500).recheck_member_ids == []   # cash matches: nothing to recheck


@pytest.mark.parametrize("payment, balance, reason", [
    (Payment(savings=200), REKHA, "savings_not_usual"),
    (Payment(savings=0, repayment=500), SUNITA, "savings_not_usual"),
    (Payment(savings=100, repayment=6000), SUNITA, "repayment_above_loan_plus_interest"),
    (Payment(savings=100, repayment=100), REKHA, "repayment_above_loan_plus_interest"),
    (Payment(savings=100, repayment=505), SUNITA, "not_multiple_of_10"),
])
def test_unusual_amounts_are_flagged(payment, balance, reason):
    assert reason in unusual_reasons(payment, balance, RULES)


def test_normal_payment_is_not_unusual():
    assert unusual_reasons(Payment(savings=100, repayment=500), SUNITA, RULES) == []


@pytest.mark.parametrize("bad", [100.0, 99.5, "100", True, None])
def test_money_must_be_whole_rupee_integers(bad):
    with pytest.raises(TypeError):
        Payment(savings=bad)


def test_negative_money_is_refused():
    with pytest.raises(ValueError):
        Entry(SAVINGS, -100)


def test_only_confirmed_entries_change_balances():
    with pytest.raises(ValueError):
        apply_confirmed(SUNITA, plan_entries(Payment(savings=100), SUNITA, RULES))


# ---- Group fund (money rules 8 and 9) ----------------------------------------------------------

from app.ledger.engine import DEPOSIT, LOAN, WITHDRAWAL, fund_after_payment, plan_fund_action  # noqa: E402


def test_loan_from_the_fund_moves_money_both_ways():
    plan = plan_fund_action(LOAN, 200, Balance(savings_total=700, loan_principal=0), fund=5000)
    assert (plan.balance_after, plan.fund_after, plan.problems) == (Balance(700, 200), 4800, [])


def test_loan_bigger_than_the_fund_is_refused():
    plan = plan_fund_action(LOAN, 6000, Balance(700, 0), fund=5000)
    assert plan.problems == ["not_enough_in_fund"] and plan.fund_after == 5000 and plan.balance_after == Balance(700, 0)


def test_withdrawal_needs_her_savings_and_the_fund():
    assert plan_fund_action(WITHDRAWAL, 300, Balance(2400, 0), fund=5000).balance_after == Balance(2100, 0)
    assert plan_fund_action(WITHDRAWAL, 3000, Balance(2400, 0), fund=5000).problems == ["not_enough_savings"]


def test_deposit_adds_to_her_savings_and_the_fund():
    plan = plan_fund_action(DEPOSIT, 100, Balance(2400, 0), fund=0)
    assert (plan.balance_after, plan.fund_after) == (Balance(2500, 0), 100)


def test_fund_actions_take_whole_rupees_only():
    with pytest.raises(TypeError):
        plan_fund_action(LOAN, 200.5, Balance(0, 0), fund=1000)


def test_confirmed_payments_go_into_the_fund():
    entries = confirm(plan_entries(Payment(savings=100, repayment=500), SUNITA, RULES))
    assert fund_after_payment(1000, entries) == 1600
