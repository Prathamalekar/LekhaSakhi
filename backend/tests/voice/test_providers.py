"""The adapters' requests and answers, against a fake HTTP transport: no network, no real keys."""

import base64
import json

import httpx
import pytest

from app.voice.providers.base import Audio, ProviderError
from app.voice.providers.sarvam import Sarvam
from app.voice.providers.server import SpeechServer
from app.voice.providers.wispr import Wispr
from tests.voice.fakes import wav

KEY = "test-key-not-real"


def transport(handler, seen):
    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)
    return httpx.MockTransport(wrapped)


def test_sarvam_listening_sends_the_audio_model_and_language():
    seen = []
    sarvam = Sarvam(KEY, transport=transport(lambda r: httpx.Response(200, json={
        "request_id": "r1", "transcript": " सौ बचत ", "language_code": "hi-IN"}), seen))
    alts = sarvam.transcribe(Audio(wav(), "turn.wav", "audio/wav"), "hi-IN")
    assert [(a.text, a.confidence) for a in alts] == [("सौ बचत", 0.0)]      # Sarvam gives no confidence
    req = seen[0]
    assert str(req.url) == "https://api.sarvam.ai/speech-to-text" and req.headers["api-subscription-key"] == KEY
    body = req.content
    for part in (b'name="model"', b"saaras:v4", b'name="language_code"', b"hi-IN", b'name="file"; filename="turn.wav"'):
        assert part in body


def test_sarvam_speaking_returns_the_decoded_wav():
    seen = []
    audio = b"RIFF....WAVEfmt "
    sarvam = Sarvam(KEY, transport=transport(lambda r: httpx.Response(200, json={
        "request_id": "r2", "audios": [base64.b64encode(audio).decode()]}), seen))
    assert sarvam.synthesize("सही है?", "hi-IN", "bulbul:v3", "ishita", 0.9) == audio
    sent = json.loads(seen[0].content)
    assert sent == {"text": "सही है?", "language_code": "hi-IN", "model": "bulbul:v3", "speaker": "ishita",
                    "pace": 0.9, "output_audio_codec": "wav"}


@pytest.mark.parametrize("status,kind", [(401, "rejected"), (403, "rejected"), (429, "rate_limit"),
                                         (400, "invalid"), (503, "server")])
def test_http_failures_become_one_error_kind_without_the_key(status, kind):
    sarvam = Sarvam(KEY, transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"error": {"message": KEY}})))
    with pytest.raises(ProviderError) as e:
        sarvam.transcribe(Audio(wav()), "hi-IN")
    assert e.value.kind == kind and KEY not in str(e.value)


def test_a_timeout_and_a_malformed_answer_are_errors_too():
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)
    with pytest.raises(ProviderError) as e:
        Sarvam(KEY, transport=httpx.MockTransport(slow)).transcribe(Audio(wav()), "hi-IN")
    assert e.value.kind == "timeout"
    with pytest.raises(ProviderError) as e:
        Sarvam(KEY, transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>"))).synthesize(
            "x", "hi-IN", "bulbul:v3", "ishita")
    assert e.value.kind == "invalid"
    with pytest.raises(ProviderError):
        Sarvam("")


def test_our_speech_server_returns_alternatives_with_confidence():
    seen = []
    server = SpeechServer("http://asr.local:9000/", transport=transport(lambda r: httpx.Response(200, json={
        "alternatives": [{"text": "सौ बचत", "confidence": 0.93}, {"text": "साठ बचत", "confidence": 1.7},
                         {"text": " ", "confidence": 0.1}]}), seen))
    alts = server.transcribe(Audio(wav()), "hi", "amounts")
    assert [(a.text, a.confidence) for a in alts] == [("सौ बचत", 0.93), ("साठ बचत", 1.0)]
    assert str(seen[0].url) == "http://asr.local:9000/transcribe" and b"amounts" in seen[0].content
    bad = SpeechServer("http://asr.local", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"alternatives": [{"text": "x", "confidence": True}]})))
    with pytest.raises(ProviderError):
        bad.transcribe(Audio(wav()), "hi", "amounts")


def test_wispr_takes_only_16khz_mono_wav_and_sends_base64_with_the_language():
    seen = []
    wispr = Wispr(KEY, transport=transport(lambda r: httpx.Response(200, json={
        "id": "w1", "text": " अगली बैठक में सिलाई पर बात होगी ", "detected_language": "hi"}), seen))
    audio = wav()
    assert wispr.transcribe(Audio(audio), "hi") == "अगली बैठक में सिलाई पर बात होगी"
    req = seen[0]
    assert req.headers["authorization"] == f"Bearer {KEY}"
    sent = json.loads(req.content)
    assert sent["language"] == ["hi"] and base64.b64decode(sent["audio"]) == audio and "context" in sent
    for other in (wav(rate=48_000), wav(channels=2), b"\x1aE\xdf\xa3webm"):
        with pytest.raises(ProviderError) as e:
            wispr.transcribe(Audio(other, "a.webm", "audio/webm"), "hi")
        assert e.value.kind == "invalid"
    assert len(seen) == 1
