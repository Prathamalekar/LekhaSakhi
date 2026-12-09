"""Attaching a type to each amount (amounts.py), driven by real and guide sentences."""

import csv
import json
from pathlib import Path

import pytest

from app.voice.parse.amounts import Alternative, parse_amounts, parse_best

FIXTURES = Path(__file__).parent / "fixtures"


def _rows():
    with (FIXTURES / "utterances.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _int(value):
    return int(value) if value else None


@pytest.mark.parametrize("row", _rows(), ids=lambda r: f"{r['source']}:{r['transcript'][:30]}")
def test_utterance_fixture(row):
    r = parse_amounts(row["transcript"])
    assert r.kind == row["kind"], r
    if row["kind"] in ("clear", "only_total"):
        assert (r.savings, r.repayment, r.fine, r.total) == (
            _int(row["savings"]), _int(row["repayment"]), _int(row["fine"]), _int(row["total"]))


def test_raw_chrome_recordings_never_crash():
    # Every transcript you captured with voice-check.html, including half-finished ones.
    items = json.loads((FIXTURES / "utterances.json").read_text(encoding="utf-8"))
    for item in items:
        for alt in item["alternatives"]:
            parse_amounts(alt["text"])


MEMBERS = [["सुनीता", "सुनिता", "sunita"], ["रेखा", "rekha"]]


def test_two_names_means_two_speakers():
    r = parse_amounts("सुनीता सौ बचत, रेखा सौ बचत", members=MEMBERS)
    assert r.kind == "two_speakers"


def test_one_name_is_fine():
    r = parse_amounts("सुनीता जी सौ बचत पाँच सौ किस्त", members=MEMBERS)
    assert (r.kind, r.savings, r.repayment) == ("clear", 100, 500)


def test_budget_is_heard_as_savings():
    # Chrome heard "बचत" as "बजट" in our own recordings.
    assert parse_amounts("बजट सौ").savings == 100


def test_remaining_is_not_savings():
    # "बचे" (remaining) must not be read as बचत.
    assert parse_amounts("180 बचे हैं").kind == "only_total"


def test_best_alternative_is_the_first_valid_one():
    alts = [Alternative("सुनीता जी", 0.9), Alternative("सौ बचत पाँच सौ किस्त", 0.8)]
    r = parse_best(alts)
    assert (r.kind, r.savings, r.repayment) == ("clear", 100, 500)


def test_disagreeing_alternatives_are_sound_alikes():
    alts = [Alternative("सौ बचत", 0.9), Alternative("साठ बचत", 0.8)]
    r = parse_best(alts)
    assert r.savings == 100 and "sound_alike" in r.warnings


def test_low_confidence_becomes_a_guess():
    r = parse_best([Alternative("सौ बचत पाँच सौ किस्त", 0.5)])
    assert r.kind == "unclear" and r.savings == 100 and "low_confidence" in r.warnings


def test_zero_confidence_means_unknown_not_low():
    r = parse_best([Alternative("सौ बचत पाँच सौ किस्त", 0.0)])
    assert r.kind == "clear"


def test_no_alternatives_is_too_noisy():
    assert parse_best([]).kind == "too_noisy"
