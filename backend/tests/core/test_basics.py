"""core: ids, time, money, hashing, phrases and errors. Pure functions, no database."""

import time
from datetime import timezone

import pytest

from app.core.errors import ApiError, fail
from app.core.hashing import canonical_json, sha256_hex
from app.core.ids import ID_LENGTH, id_time_ms, is_id, new_id
from app.core.money import WholeRupees, rupees
from app.core.phrases import Line, phrases, say
from app.core.time import INDIA_TZ, now, today, zone


# ids
def test_ids_are_ulids_that_sort_in_creation_order():
    ids = [new_id() for _ in range(5000)]       # many share a millisecond
    assert all(len(i) == ID_LENGTH and is_id(i) for i in ids)
    assert ids == sorted(ids) and len(set(ids)) == len(ids)


def test_an_id_carries_its_creation_time():
    before = time.time_ns() // 1_000_000
    made = new_id()
    after = time.time_ns() // 1_000_000
    assert before <= id_time_ms(made) <= after


def test_is_id_refuses_other_text():
    assert not is_id("1") and not is_id(1) and not is_id("01ARZ3NDEKTSV4RRFFQ69G5FAI")   # I is not Crockford
    assert not is_id(new_id().lower())
    assert not is_id("81ARZ3NDEKTSV4RRFFQ69G5FAV")   # above the 128-bit range


# time
def test_now_is_timezone_aware_utc():
    assert now().tzinfo == timezone.utc


def test_today_falls_back_to_india_when_the_zone_is_broken():
    assert zone("Not/AZone").utcoffset(None).total_seconds() == 5.5 * 3600
    assert today("Not/AZone") == today(INDIA_TZ)


# money
@pytest.mark.parametrize("bad", [100.5, 100.0, "100", True, None])
def test_rupees_refuses_anything_but_int(bad):
    with pytest.raises(TypeError):
        rupees(bad)


def test_rupees_refuses_negatives_and_amounts_above_the_limit():
    assert rupees(0) == 0 and rupees(50_000, limit=50_000) == 50_000
    with pytest.raises(ValueError):
        rupees(-1)
    with pytest.raises(ValueError):
        rupees(50_001, limit=50_000)


def test_whole_rupees_column_checks_before_the_database():
    column = WholeRupees()
    assert column.process_bind_param(None, None) is None
    assert column.process_bind_param(600, None) == 600
    with pytest.raises(TypeError):
        column.process_bind_param(600.5, None)


# hashing
def test_canonical_json_is_sorted_compact_utf8():
    assert canonical_json({"b": 1, "a": ["सौ", None, True]}) == '{"a":["सौ",null,true],"b":1}'.encode()
    assert canonical_json({"a": 1, "b": 2}) == canonical_json({"b": 2, "a": 1})


@pytest.mark.parametrize("bad", [{"amount": 100.5}, {"x": [1.0]}, {1: "int key"}, {"when": object()}])
def test_canonical_json_refuses_what_another_language_could_print_differently(bad):
    with pytest.raises(TypeError):
        canonical_json(bad)


def test_sha256_hex():
    assert sha256_hex(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert len(sha256_hex(canonical_json({"a": 1}))) == 64


# phrases and errors
def test_say_builds_the_spoken_and_shown_line():
    line = say("balance_savings", name=("सुनीता", "Sunita"), amount=2500)
    assert isinstance(line, Line)
    assert "दो हज़ार पाँच सौ" in line.speak and "₹2,500" in line.show and "Sunita" in line.show


def test_say_refuses_a_language_without_number_words():
    with pytest.raises(ValueError):
        say("saved", lang="ta")


def test_fail_raises_a_spoken_error():
    with pytest.raises(ApiError) as caught:
        fail("too_noisy", "too_noisy", 422)
    err = caught.value
    assert (err.status, err.code) == (422, "too_noisy")
    assert (err.speak, err.show) == (phrases()["too_noisy"]["speak"], phrases()["too_noisy"]["show"])
    assert err.message == err.show


def test_api_error_is_the_error_fail_raises():
    import pytest

    from app.core.errors import ApiError, api_error, fail

    built = api_error("unknown_member", "attendance_unknown_member", 422)
    with pytest.raises(ApiError) as raised:
        fail("unknown_member", "attendance_unknown_member", 422)
    got = raised.value
    assert (built.status, built.code, built.message, built.speak, built.show) == \
        (got.status, got.code, got.message, got.speak, got.show)
    assert built.speak and built.show
