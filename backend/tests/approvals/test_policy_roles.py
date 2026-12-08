"""A rule that needs the CRP counts her once; the rest of the count must be office bearers."""

from app.approvals.policy import approved_by, still_needed


def test_the_crp_counts_once_and_office_bearers_make_up_the_rest():
    for kind in ("revoke_device", "recovery", "cutoff"):
        assert still_needed(kind, {}, []) == 3
        assert still_needed(kind, {}, ["president", "secretary", "treasurer"]) == 1     # no CRP yet
        assert still_needed(kind, {}, ["crp", "crp"]) == 2                              # two CRPs, no office bearer
        assert not approved_by(kind, {}, ["crp", "crp", "president"])
        assert approved_by(kind, {}, ["crp", "president", "treasurer"])


def test_rules_without_a_required_role_are_unchanged():
    assert approved_by("loan", {"amount": 5000}, ["president", "secretary"])
    assert still_needed("loan", {"amount": 20000}, ["president", "secretary"]) == 1
