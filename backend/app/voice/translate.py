"""Machine-translate the Hindi phrases into another language's pack, for a speaker to check.

    cd backend && read -rs SARVAM_API_KEY && export SARVAM_API_KEY && .venv/bin/python -m app.voice.translate --to mr

or on the server: docker compose exec app python -m app.voice.translate --to mr --out - > phrases.json

Each Hindi line (`speak`) goes through Sarvam's translate (mayura:v1, everyday speech, a woman
speaking); its Roman line (`show`) is the translation transliterated into Roman letters. Each
`{placeholder}` is shielded as a token before it is sent and must come back exactly once in both
lines; a line where it does not is left out, and the app says that line in Hindi (core.phrases).
Lines already in the file are kept, so a run stopped by a rate limit goes on where it stopped.
The file is marked as machine-made: `_machine.checked_by` stays empty until a speaker has read it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ..core.phrases import LANG_DIR, phrases
from .language_pack import DEFAULT_LANGUAGE
from .providers.base import ProviderError

PLACEHOLDER = re.compile(r"\{(\w+)\}")
MAX_INPUT = 1000                # mayura:v1's limit, in characters
SAVE_EVERY = 25


class Translator(Protocol):
    def translate(self, text: str, source: str, target: str) -> str: ...
    def transliterate(self, text: str, source: str, target: str = "en-IN") -> str: ...


def shield(text: str) -> tuple[str, list[str]]:
    """'{name} जी' -> ('X0X जी', ['name']): tokens a translator leaves alone."""
    names: list[str] = []

    def token(m: re.Match[str]) -> str:
        names.append(m.group(1))
        return f"X{len(names) - 1}X"

    return PLACEHOLDER.sub(token, text), names


def unshield(text: str, names: list[str]) -> str | None:
    """Put the placeholders back; None if any token was lost, doubled or changed."""
    for i, name in enumerate(names):
        token = f"X{i}X"
        if text.count(token) != 1:
            return None
        text = text.replace(token, "{" + name + "}")
    return None if re.search(r"X\d+X", text) else text


def translate_one(t: Translator, hindi: dict[str, str], source: str, target: str) -> dict[str, str] | None:
    shielded, names = shield(hindi["speak"])
    if not re.sub(r"X\d+X", "", shielded).strip(" ,.।?!:-"):
        return dict(hindi)          # nothing but slots (or empty, on purpose): the same in every language
    if len(shielded) > MAX_INPUT:
        return None
    native = t.translate(shielded, source, target)
    roman = t.transliterate(native, target)
    speak, show = unshield(native, names), unshield(roman, names)
    if speak is None or show is None or set(PLACEHOLDER.findall(hindi["show"])) != set(names):
        return None
    return {"speak": speak, "show": show}


def translate_all(t: Translator, target: str, done: dict[str, Any], *, save=None,
                  pause: float = 0.0, log=print) -> tuple[dict[str, Any], list[str]]:
    """Every Hindi phrase not yet in `done`; returns the file's content and the keys left out."""
    from .language_pack import language_pack

    source, to = language_pack(DEFAULT_LANGUAGE).speech_code, _speech_code(target)
    out = dict(done)
    skipped: list[str] = []
    todo = [k for k in phrases(DEFAULT_LANGUAGE) if k not in done]
    for n, key in enumerate(todo, start=1):
        for attempt in range(4):
            try:
                line = translate_one(t, phrases(DEFAULT_LANGUAGE)[key], source, to)
                break
            except ProviderError as exc:
                if exc.kind == "invalid":   # Sarvam refused this one line: leave it in Hindi, go on
                    line = None
                    break
                if exc.kind not in ("rate_limit", "server", "timeout") or attempt == 3:
                    raise
                time.sleep(2 ** attempt * 5)
        if line is None:
            skipped.append(key)
        else:
            out[key] = line
        if save and n % SAVE_EVERY == 0:
            save(out)
            log(f"{n}/{len(todo)}")
        if pause:
            time.sleep(pause)
    return out, skipped


def _speech_code(lang: str) -> str:
    pack = LANG_DIR / lang / "pack.json"
    if not pack.is_file():
        raise SystemExit(f"no pack for {lang!r}: make voice/lang/{lang}/pack.json first")
    return json.loads(pack.read_text(encoding="utf-8"))["speech_code"]


def with_header(lines: dict[str, Any], skipped: list[str]) -> dict[str, Any]:
    head = {"_about": "Machine-translated from the Hindi phrases by python -m app.voice.translate. A line missing "
                      "here is said in Hindi. Needs a speaker's check before a pilot.",
            "_machine": {"by": "sarvam mayura:v1", "on": date.today().isoformat(), "checked_by": "",
                         "left_in_hindi": sorted(skipped)}}
    return head | {k: v for k, v in sorted(lines.items()) if not k.startswith("_")}


def main(argv: list[str] | None = None) -> None:
    from ..core.settings import get_settings
    from .providers.sarvam import Sarvam

    parser = argparse.ArgumentParser(prog="python -m app.voice.translate", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", required=True, help="the language pack's code, e.g. mr")
    parser.add_argument("--out", help="where to write (default voice/lang/<code>/phrases.json; - for stdout)")
    parser.add_argument("--again", action="store_true", help="translate every line again, not only the missing ones")
    args = parser.parse_args(argv)
    if args.to == DEFAULT_LANGUAGE:
        raise SystemExit("Hindi is the source")
    key = get_settings().sarvam_api_key
    if not key:
        raise SystemExit("SARVAM_API_KEY: key not set")
    path = None if args.out == "-" else Path(args.out or LANG_DIR / args.to / "phrases.json")
    done: dict[str, Any] = {}
    if path is not None and path.is_file() and not args.again:
        done = {k: v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if not k.startswith("_")}

    def save(lines: dict[str, Any], skipped: list[str] | None = None) -> None:
        if path is not None:
            path.write_text(json.dumps(with_header(lines, skipped or []), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")

    log = (lambda m: print(m, file=sys.stderr))
    lines, skipped = translate_all(Sarvam(key, timeout=30.0), args.to, done, save=save, log=log)
    if path is None:
        print(json.dumps(with_header(lines, skipped), ensure_ascii=False, indent=2))
    else:
        save(lines, skipped)
    log(f"{len(lines)} lines in {args.to}; {len(skipped)} left in Hindi")


if __name__ == "__main__":
    main()
