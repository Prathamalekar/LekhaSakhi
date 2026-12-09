"""Names across scripts (language/names.py), using what Chrome really returned for this group."""

from app.voice.parse.names import NameIndex, Person, devanagari_to_roman, roman_to_devanagari, spelled_letters

GROUP = [Person(1, "sangeeta", "sangeeta"), Person(2, "anita", "anita")]   # typed in English only


def test_english_names_get_a_devanagari_spelling_for_the_voice():
    assert roman_to_devanagari("sangeeta") == "संगीता"
    assert roman_to_devanagari("anita") == "अनिता"
    assert roman_to_devanagari("meena") == "मीना"
    assert roman_to_devanagari("rekha") == "रेखा"


def test_devanagari_speech_matches_english_names():
    idx = NameIndex(GROUP)
    assert idx.resolve("अनिता")[0].name_roman == "anita"
    assert idx.resolve("संगीतइता")[0].name_roman == "sangeeta"     # Chrome's actual spelling
    assert idx.resolve("Sangeeta ji")[0].name_roman == "sangeeta"


def test_money_words_and_numbers_are_not_names():
    idx = NameIndex(GROUP)
    for word in ("बचत", "सौ", "किस्त", "हाँ", "लोन"):
        assert idx.resolve(word)[0] is None


def test_spelled_out_letters_are_decoded_but_not_guessed():
    assert spelled_letters("एएलएचआईए") == "alhia"
    assert spelled_letters("अनिता") is None
    assert NameIndex(GROUP).resolve("एएलएचआईए")[0] is None          # not close to anyone: stays unknown
    assert NameIndex([Person(7, "Alia", "आलिया")]).resolve("एएलएचआईए")[0].id == 7


def test_mentions_in_a_real_sentence():
    idx = NameIndex(GROUP)
    found = idx.mentions("तो अनिता मैं चाहता हूं भर के हम संगीतइता की मदद करना पसंद करेेंगे")
    assert [(m.member.name_roman, m.heard) for m in found] == [("anita", "अनिता"), ("sangeeta", "संगीतइता")]


def test_two_close_members_are_not_guessed():
    idx = NameIndex([Person(1, "Sunita", "सुनीता"), Person(2, "Sunita Devi", "सुनीता देवी"), Person(3, "Anita", "अनिता")])
    assert idx.resolve("सुनीता")[0].id == 1                           # exact wins
    assert devanagari_to_roman("सुनीता") == "suneetaa"
