"""listen, speak and dictate: the provider chain, the limits and the cache."""

import pytest

from app.core.errors import ApiError
from app.voice.dictate import dictate
from app.voice.listen import MAX_AUDIO_BYTES, listen
from app.voice.providers.base import Audio
from app.voice.speak import CACHE_SIZE, clear_cache, speak
from tests.voice.fakes import FakeDictator, FakeListener, FakeSpeaker, wav


def test_listen_asks_our_server_first_and_falls_back_to_sarvam():
    server = FakeListener("server", error="timeout")
    sarvam = FakeListener("sarvam", [("सौ बचत", 0.0)])
    heard = listen(Audio(wav()), "hi", "amounts", listeners=[server, sarvam])
    assert heard.provider == "sarvam" and heard.alternatives[0].text == "सौ बचत"
    assert server.calls[0][1] == ("hi", "amounts") and sarvam.calls[0][1] == ("hi-IN",)


def test_listen_stops_at_the_first_service_that_hears_something():
    server = FakeListener("server", [("सौ बचत", 0.9), ("साठ बचत", 0.4)])
    sarvam = FakeListener("sarvam", [("x", 0.0)])
    heard = listen(Audio(wav()), listeners=[server, sarvam])
    assert heard.provider == "server" and len(heard.alternatives) == 2 and not sarvam.calls
    silent = listen(Audio(wav()), listeners=[FakeListener("server"), FakeListener("sarvam")])
    assert silent.alternatives == [] and silent.provider == "sarvam"


@pytest.mark.parametrize("audio,listeners,code,status", [
    (Audio(wav()), [], "key_not_set", 503),
    (Audio(b""), [FakeListener("sarvam")], "audio_empty", 422),
    (Audio(b"x" * (MAX_AUDIO_BYTES + 1)), [FakeListener("sarvam")], "audio_too_long", 413),
    (Audio(wav()), [FakeListener("server", error="server"), FakeListener("sarvam", error="rejected")], "listen_failed", 502),
])
def test_listen_refusals_carry_a_spoken_reason(audio, listeners, code, status):
    with pytest.raises(ApiError) as e:
        listen(audio, listeners=listeners)
    assert (e.value.code, e.value.status) == (code, status) and e.value.speak


def test_fixed_prompts_are_cached_and_personal_lines_are_not():
    clear_cache()
    speaker = FakeSpeaker()
    first = speak("सही है?", "hi", speaker=speaker, fixed=True)
    again = speak("सही है?", "hi", speaker=speaker, fixed=True)
    assert (first.cached, again.cached, again.provider) == (False, True, "cache") and first.audio == again.audio
    assert speaker.calls == [("सही है?", "hi-IN", "bulbul:v3", "ishita", 1.0)]
    speak("सुनीता जी, बचत सौ रुपये। सही है?", speaker=speaker)
    speak("सुनीता जी, बचत सौ रुपये। सही है?", speaker=speaker)
    assert len(speaker.calls) == 3
    # a cached prompt plays even with no key set
    assert speak("सही है?", speaker=None, fixed=True).cached


def test_the_cache_is_bounded():
    clear_cache()
    speaker = FakeSpeaker()
    for i in range(CACHE_SIZE + 5):
        speak(f"line {i}", speaker=speaker, fixed=True)
    assert not speak("line 0", speaker=speaker, fixed=True).cached
    assert speak(f"line {CACHE_SIZE + 4}", speaker=speaker, fixed=True).cached


@pytest.mark.parametrize("kwargs,code", [
    ({"text": "x" * 501}, "text_too_long"), ({"text": " "}, "text_empty"), ({"text": "हाँ", "pace": 3.0}, "pace_out_of_range"),
    ({"text": "हाँ", "voice": "robot"}, "voice_unknown"), ({"text": "हाँ", "speaker": None}, "key_not_set"),
    ({"text": "हाँ", "speaker": FakeSpeaker(error="server")}, "speak_failed")])
def test_speak_refusals(kwargs, code):
    clear_cache()
    kwargs.setdefault("speaker", FakeSpeaker())
    text = kwargs.pop("text")
    with pytest.raises(ApiError) as e:
        speak(text, **kwargs)
    assert e.value.code == code and e.value.speak


def test_dictate_uses_wispr_then_sarvam_and_never_without_a_service():
    wispr = FakeDictator("wispr", error="invalid")           # e.g. the browser sent webm, not 16 kHz WAV
    sarvam = FakeDictator("sarvam", "सिलाई मशीन के लिए  बात हुई")
    said = dictate(Audio(wav()), "hi", dictators=[wispr, sarvam])
    assert (said.text, said.provider) == ("सिलाई मशीन के लिए बात हुई", "sarvam") and wispr.calls == 1
    assert dictate(Audio(wav()), dictators=[FakeDictator("wispr", "ठीक")]).provider == "wispr"
    with pytest.raises(ApiError) as e:
        dictate(Audio(wav()), dictators=[])
    assert e.value.code == "key_not_set"
