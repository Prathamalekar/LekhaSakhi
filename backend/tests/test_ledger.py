"""The money rules (ledger/engine.py, ledger/reconcile.py), starting with the guide's worked examples."""

import pytest

from app.language.amounts import parse_amounts
from app.language.intents import cash_count, one_amount, which_field, yes_no
from app.core.phrases import say
from app.language.speak_numbers import read_back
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


# ---- Definitions: bachat, kisht, khata (docs/ARCHITECTURE.md) ----------------------------------

from app.ledger.engine import (DEPOSIT, LOAN, WITHDRAWAL, khata, normalise_payment,  # noqa: E402
                               payment_from_total, plan_fund_action)


def test_interest_is_the_monthly_rate_shared_over_the_months_meetings():
    assert interest_due(5000, 1, meetings_per_month=1) == 50     # monthly
    assert interest_due(5000, 1, meetings_per_month=2) == 25     # fortnightly
    assert interest_due(5000, 1, meetings_per_month=4) == 13     # weekly: 12.50 rounds half up
    weekly = GroupRules(100, 1, meetings_per_month=4)
    assert _by_type(plan_entries(Payment(repayment=500), SUNITA, weekly)) == {INTEREST: 13, PRINCIPAL: 487}


def test_a_total_is_split_by_definition_bachat_first_then_kisht():
    assert payment_from_total(600, SUNITA, RULES) == Payment(savings=100, repayment=500)   # she has a loan
    assert payment_from_total(600, REKHA, RULES) == Payment(savings=600)                 # no loan: all bachat
    assert payment_from_total(60, SUNITA, RULES) == Payment(savings=60)                  # less than the bachat


def test_no_loan_means_no_kisht_the_money_is_her_bachat():
    payment, notes = normalise_payment(Payment(savings=100, repayment=500), REKHA, RULES)
    assert payment == Payment(savings=600) and notes == ["no_loan_kisht_to_bachat"]


def test_kisht_above_loan_plus_interest_moves_the_extra_to_bachat():
    small = Balance(savings_total=1000, loan_principal=300)          # interest due 3
    payment, notes = normalise_payment(Payment(repayment=500), small, RULES)
    assert payment == Payment(savings=197, repayment=303) and notes == ["extra_kisht_to_bachat"]
    assert normalise_payment(Payment(savings=100, repayment=500), SUNITA, RULES) == (Payment(savings=100, repayment=500), [])


def test_khata_is_computed_from_everyones_balances_not_stored():
    k = khata([SUNITA, REKHA, MEENA], opening_earnings=500, confirmed=[])
    assert (k.savings, k.earnings, k.loans_out, k.corpus, k.available) == (7000, 500, 8000, 7500, -500)


def test_a_payment_changes_the_khata_through_her_balances_only_once():
    before = khata([SUNITA], 0, [])
    entries = confirm(plan_entries(Payment(savings=100, repayment=500), SUNITA, RULES))
    after = khata([apply_confirmed(SUNITA, entries)], 0, entries)
    # bachat +100, interest earned +50, loan down 450: the khata grows by exactly the 600 paid
    assert after.available - before.available == 600


def test_loan_from_the_khata():
    plan = plan_fund_action(LOAN, 200, Balance(savings_total=700, loan_principal=0), available=5000)
    assert (plan.balance_after, plan.fund_after, plan.problems) == (Balance(700, 200), 4800, [])
    refused = plan_fund_action(LOAN, 6000, Balance(700, 0), available=5000)
    assert refused.problems == ["not_enough_in_fund"] and refused.balance_after == Balance(700, 0)


def test_withdrawal_needs_her_savings_and_the_khata():
    assert plan_fund_action(WITHDRAWAL, 300, Balance(2400, 0), available=5000).balance_after == Balance(2100, 0)
    assert plan_fund_action(WITHDRAWAL, 3000, Balance(2400, 0), available=5000).problems == ["not_enough_savings"]


def test_deposit_adds_to_her_savings():
    plan = plan_fund_action(DEPOSIT, 100, Balance(2400, 0), available=0)
    assert (plan.balance_after, plan.fund_after) == (Balance(2500, 0), 100)


def test_khata_actions_take_whole_rupees_only():
    with pytest.raises(TypeError):
        plan_fund_action(LOAN, 200.5, Balance(0, 0), available=1000)
