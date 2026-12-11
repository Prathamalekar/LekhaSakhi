"""Optional voice match: "does this sound like her?" Advisory only.

A score never approves money or signs anything; it can only add a gentle "please say your PIN
too". It needs her voice_match consent, a configured speaker model (app.state.voice_model;
none means "voice match not set") and an anti-spoofing (liveness) score on every clip.
Audio is never stored. The averaged embedding is encrypted with the field key
(core.crypto, context "voiceprint:<member id>"); withdrawing consent deletes it.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from typing import Protocol

from sqlmodel import Session

from ..core.crypto import open_field, seal_field
from ..core.errors import api_error, fail
from ..core.phrases import count_line
from ..core.settings import Settings
from ..core.time import now
from .consent import require_consent
from .models import Voiceprint

MIN_SAMPLES = 3
MATCH_AT = 0.80          # cosine similarity
LIVE_AT = 0.5            # the model's anti-spoofing score, 0 to 1
MAX_CLIP_BYTES = 2_000_000


class VoiceModel(Protocol):
    """A speaker-embedding model with an anti-spoofing score."""
    name: str

    def embed(self, audio: bytes) -> tuple[list[float], float]: ...


@dataclass(frozen=True)
class VoiceCheck:
    score: float
    live: bool
    matches: bool
    advisory: bool = True


def _model(model: VoiceModel | None) -> VoiceModel:
    if model is None:
        raise api_error("voice_match_not_set", "voice_match_not_set", 503)
    return model


def _unit(vector: list[float]) -> list[float]:
    size = math.sqrt(sum(x * x for x in vector))
    if not vector or size == 0 or not math.isfinite(size):
        fail("voice_unclear", "voice_unclear", 422)
    return [x / size for x in vector]


def _embed(model: VoiceModel, clip: bytes) -> list[float]:
    if not clip or len(clip) > MAX_CLIP_BYTES:
        fail("voice_clip_size", "voice_clip_size", 422)
    vector, liveness = model.embed(clip)
    if liveness < LIVE_AT:
        fail("voice_not_live", "voice_not_live", 422)
    return _unit(vector)


def _pack(vector: list[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def _unpack(raw: bytes) -> list[float]:
    return list(struct.unpack(f"<{len(raw) // 4}f", raw))


def _context(member_id: str) -> str:
    return f"voiceprint:{member_id}"


def enrol_voice(session: Session, member, clips: list[bytes], model: VoiceModel | None, settings: Settings, *,
                enrolled_by: str) -> Voiceprint:
    """Store her voiceprint from at least three live clips. Replaces an earlier one."""
    require_consent(session, member.id, "voice_match")
    model = _model(model)
    if len(clips) < MIN_SAMPLES:
        fail("voice_samples_few", "voice_samples_few", 422, count=count_line(MIN_SAMPLES))
    vectors = [_embed(model, c) for c in clips]
    if len({len(v) for v in vectors}) != 1:
        fail("voice_unclear", "voice_unclear", 422)
    average = _unit([sum(xs) / len(vectors) for xs in zip(*vectors)])
    sealed = seal_field(settings, _pack(average), _context(member.id))
    row = session.get(Voiceprint, member.id)
    if row is None:
        row = Voiceprint(member_id=member.id, group_id=member.group_id, sealed_embedding=sealed, model=model.name,
                         samples=len(clips), enrolled_by=enrolled_by)
    else:
        row.sealed_embedding, row.model, row.samples = sealed, model.name, len(clips)
        row.enrolled_by, row.enrolled_at = enrolled_by, now()
    session.add(row)
    session.flush()
    return row


def check_voice(session: Session, member, clip: bytes, model: VoiceModel | None, settings: Settings) -> VoiceCheck:
    """How much this clip sounds like her. Advisory: never a yes for money."""
    require_consent(session, member.id, "voice_match")
    model = _model(model)
    row = session.get(Voiceprint, member.id)
    if row is None:
        raise api_error("voice_not_enrolled", "voice_not_enrolled", 404)
    if row.model != model.name:
        fail("voice_model_changed", "voice_model_changed", 409)
    stored = _unpack(open_field(settings, row.sealed_embedding, _context(member.id)))
    if not clip or len(clip) > MAX_CLIP_BYTES:
        fail("voice_clip_size", "voice_clip_size", 422)
    vector, liveness = model.embed(clip)
    live = liveness >= LIVE_AT
    heard = _unit(vector)
    if len(heard) != len(stored):
        fail("voice_model_changed", "voice_model_changed", 409)
    score = round(sum(a * b for a, b in zip(heard, stored)), 4)
    return VoiceCheck(score=score, live=live, matches=live and score >= MATCH_AT)
