"""Her language for this request: what every spoken line and number word is said in.

The phone sends `X-Language: mr` (her choice on its Settings screen). `LanguageMiddleware` keeps
it for the request when that language's pack is complete enough to speak (voice/lang/<code>/ has
pack.json and phrases.json); otherwise, and with no header, the app speaks Hindi. `say` reads it,
so no route passes a language by hand. A line not yet translated is said whole in Hindi, never
half and half (core.phrases).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

DEFAULT_LANGUAGE = "hi"
HEADER = "x-language"

_current: ContextVar[str] = ContextVar("language", default=DEFAULT_LANGUAGE)


@lru_cache(maxsize=1)
def spoken_languages() -> tuple[str, ...]:
    """The languages the app can speak: a pack and its phrases. Hindi first."""
    from .phrases import LANG_DIR

    found = sorted(p.name for p in LANG_DIR.iterdir()
                   if (p / "pack.json").is_file() and (p / "phrases.json").is_file())
    return tuple(sorted(found, key=lambda code: code != DEFAULT_LANGUAGE))


def current() -> str:
    return _current.get()


def chosen(value: str | None) -> str:
    """The language a request asked for, if the app speaks it; else Hindi."""
    code = (value or "").strip().lower()[:8]
    return code if code in spoken_languages() else DEFAULT_LANGUAGE


@contextmanager
def speaking(lang: str) -> Iterator[None]:
    """Speak this language inside the block (a job, a test, a phone's fixtures)."""
    token = _current.set(chosen(lang))
    try:
        yield
    finally:
        _current.reset(token)


class LanguageMiddleware:
    """Pure ASGI, so the choice is in the context the route (and its thread) runs in."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        asked = next((v.decode("latin-1") for k, v in scope.get("headers", [])
                      if k.decode("latin-1").lower() == HEADER), None)
        token = _current.set(chosen(asked))
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)
