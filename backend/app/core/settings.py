"""Reads the settings once and works out which providers are usable.

Every variable is optional. A provider chosen without its key falls back to
the browser and reports "key not set". Keys are never logged or returned:
the key fields are excluded from repr() and /api/config only reports status.

Secrets (the API keys and DATABASE_URL, which holds a password) come from the
environment or, when OPENBAO_ADDR is set, from one OpenBao KV v2 secret whose
field names match the variable names. A variable set in the environment wins.
An unreachable vault is logged and treated as "key not set", never a crash.
Secrets never come from the repo: only .env.example, with empty values, is in git.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from functools import lru_cache

import base64
import re

import httpx
from sqlalchemy import make_url

APP_VERSION = "0.1.0"
READY, KEY_NOT_SET, NOT_RUNNING = "ready", "key not set", "not running"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_GEMINI_FALLBACK = "gemini-3.5-flash-lite"
DEFAULT_VAULT_PATH = "secret/data/lekhasakhi"
DEFAULT_WEBAUTHN_ORIGINS = ("http://localhost:8080", "http://localhost:5173")   # KV v2: <mount>/data/<name>
DEFAULT_APP_ORIGINS = ("https://localhost",)   # the Android app (Capacitor's androidScheme https)
DEFAULT_ANDROID_PACKAGE = "in.onera.lekhasakhi"
ANDROID_ORIGIN = "android:apk-key-hash:"
SECRET_NAMES = ("DATABASE_URL", "POSTGRES_PASSWORD", "SARVAM_API_KEY", "WISPR_API_KEY", "GEMINI_API_KEY",
                "FIELD_ENCRYPTION_KEY", "GOOGLE_VISION_API_KEY", "TWILIO_AUTH_TOKEN", "RAZORPAY_KEY_SECRET",
                "RAZORPAY_WEBHOOK_SECRET")
log = logging.getLogger("lekhasakhi.settings")


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _env(name: str, default: str) -> str:
    value = os.getenv(name, "")
    return value.strip() or default


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        return min(high, max(low, int(_env(name, str(default)))))
    except ValueError:
        return default


def android_fingerprints(value: str) -> tuple[str, ...]:
    """The app's signing-certificate SHA-256 fingerprints, as Android prints them (AB:CD:...),
    comma-separated. A malformed one stops the app: a passkey would silently never verify."""
    out = []
    for raw in value.split(","):
        hex_digits = raw.strip().replace(":", "").upper()
        if not hex_digits:
            continue
        if not re.fullmatch(r"[0-9A-F]{64}", hex_digits):
            raise ValueError("ANDROID_CERT_FINGERPRINTS: each must be a SHA-256 fingerprint (32 bytes, AB:CD:...)")
        out.append(":".join(hex_digits[i:i + 2] for i in range(0, 64, 2)))
    return tuple(out)


def android_origin(fingerprint: str) -> str:
    """The origin Android's Credential Manager reports for an app signed with this certificate."""
    digest = bytes.fromhex(fingerprint.replace(":", ""))
    return ANDROID_ORIGIN + base64.urlsafe_b64encode(digest).decode().rstrip("=")


def read_vault(addr: str, token: str, path: str = DEFAULT_VAULT_PATH, timeout: float = 5.0) -> dict[str, str]:
    """The fields of one OpenBao (or Vault) KV v2 secret. Empty when the vault is unset or unreachable."""
    if not addr or not token:
        return {}
    url = f"{addr.rstrip('/')}/v1/{path.strip('/')}"
    try:
        response = httpx.get(url, headers={"X-Vault-Token": token}, timeout=timeout)
        response.raise_for_status()
        data = response.json()["data"]["data"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        # Logs the secret's path and the error's type only, never a value.
        log.warning("OpenBao secret %s could not be read (%s); keys count as not set.",  # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
                    path, type(exc).__name__)
        return {}
    return {k: str(v) for k, v in data.items() if k in SECRET_NAMES and v not in (None, "")}


def _secrets_from_env_or_vault() -> dict[str, str]:
    from_env = {name: _env(name, "") for name in SECRET_NAMES}
    if all(from_env.values()):
        return from_env
    vault = read_vault(_env("OPENBAO_ADDR", ""), _env("OPENBAO_TOKEN", ""),
                       _env("OPENBAO_SECRET_PATH", DEFAULT_VAULT_PATH))
    return {name: from_env[name] or vault.get(name, "") for name in SECRET_NAMES}



def with_password(url: str, password: str) -> str:
    """DATABASE_URL with POSTGRES_PASSWORD added when the URL has none. No URL in the repo carries
    a password: Compose passes it beside the URL, and the dev and CI databases need none."""
    if not url or not password:
        return url
    parsed = make_url(url)
    if parsed.password is not None:
        return url
    return parsed.set(password=password).render_as_string(hide_password=False)

@dataclass(frozen=True)
class Settings:
    # DATABASE_URL, with POSTGRES_PASSWORD added; no default, so the app never falls back to a
    # database without a password. Docker Compose, the tests and live-sync.sh always set it.
    database_url: str = field(default="", repr=False)   # holds a password
    tz: str = "Asia/Kolkata"
    seed_on_start: bool = False             # the app starts empty; the demo group is one tap away
    stt_provider: str = "browser"
    tts_provider: str = "browser"
    sarvam_api_key: str = field(default="", repr=False)
    # Gemini for messy sentences (`llm_extract`): "none" (default) or "gemini", with GEMINI_API_KEY.
    llm_provider: str = "none"
    # Our own listening server (IndicConformer behind POST <url>/transcribe), tried before Sarvam.
    speech_server_url: str = ""
    # Our own passbook reader (Tesseract with Hindi data, or PaddleOCR, behind POST <url>/ocr).
    ocr_server_url: str = ""
    # Prototype services (docs/PROTOTYPE_PLAN.md): hosted APIs now, our own servers later behind the
    # same functions. Google Cloud Vision reads passbook photos when OCR_SERVER_URL is not set.
    google_vision_api_key: str = field(default="", repr=False)
    # Twilio: WhatsApp messages (the sandbox for the prototype) and voice calls.
    twilio_account_sid: str = ""
    twilio_auth_token: str = field(default="", repr=False)
    twilio_whatsapp_from: str = ""          # e.g. whatsapp:+14155238886 (the sandbox number)
    twilio_call_from: str = ""              # the Twilio phone number calls come from, +1...
    # This server's own public address (https://...), for what an outside service fetches from it:
    # Twilio fetches a voice note's audio here. Empty: voice notes are "not set".
    public_url: str = ""
    # Razorpay (test mode for the prototype): UPI payment links and the "paid" notification.
    razorpay_key_id: str = ""
    razorpay_key_secret: str = field(default="", repr=False)
    razorpay_webhook_secret: str = field(default="", repr=False)
    # Wispr Flow for dictated notes only, never for money.
    wispr_api_key: str = field(default="", repr=False)
    voice_timeout_seconds: int = 15
    proposal_expiry_seconds: int = 300      # how often the job marks unsigned proposals expired; 0: off
    # The append-only public log each day's fingerprint (hashes only) is sent to (trust.anchor).
    # Empty: the root is kept and served to federations, and each night's try says "not set".
    fingerprint_log_url: str = ""
    log_level: str = "info"
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_fallback_model: str = DEFAULT_GEMINI_FALLBACK   # "none" turns it off
    notes_timeout_seconds: int = 30
    notes_max_utterances: int = 2000
    # Passkeys (WebAuthn). The relying party is the site's domain; the origins are the exact
    # addresses the app is opened at. localhost counts as secure, so the defaults work locally.
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "Lekha Sakhi"
    webauthn_origins: tuple[str, ...] = DEFAULT_WEBAUTHN_ORIGINS
    # The Android app (S4). Its passkeys come through Credential Manager, which reports the
    # origin android:apk-key-hash:<signing certificate>, so each fingerprint adds one origin and
    # is listed in /.well-known/assetlinks.json. Empty: no Android app is linked.
    android_package: str = DEFAULT_ANDROID_PACKAGE
    android_cert_fingerprints: tuple[str, ...] = ()
    # Pages on another origin that may call the API (CORS). The Android app's bundled page runs at
    # https://localhost (Capacitor) and calls the server's own address. Calls carry a bearer
    # token, never a cookie, so no credentials are allowed cross-origin.
    app_origins: tuple[str, ...] = DEFAULT_APP_ORIGINS
    # Sign-in. Requests with a device-bound access token act as that person. Off by default: every
    # request needs a token. On (DEV_SIGN_IN=true), a request without a token runs as the local
    # development user; the browser screens have no sign-in yet, so docker-compose turns it on for
    # the local run. The app refuses to start with it on unless the site is localhost.
    dev_sign_in: bool = False
    # Office bearers' thumbs that open a meeting (MEETING_OPEN_SIGNATURES): 3 by the rules; 1 or 2
    # only for a demonstration. It never changes what moves money or seals a meeting.
    meeting_open_signatures: int = 3
    # AES-256-GCM key for sensitive fields (a voiceprint), 32 bytes as base64url. Unset: the
    # functions that need it refuse with "key not set".
    field_encryption_key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        secrets = _secrets_from_env_or_vault()
        return cls(
            database_url=with_password(secrets["DATABASE_URL"], secrets["POSTGRES_PASSWORD"]),
            tz=_env("TZ", "Asia/Kolkata"),
            seed_on_start=_flag(os.getenv("SEED_ON_START"), False),
            stt_provider=_env("STT_PROVIDER", "browser").lower(),
            tts_provider=_env("TTS_PROVIDER", "browser").lower(),
            sarvam_api_key=secrets["SARVAM_API_KEY"],
            llm_provider=_env("LLM_PROVIDER", "none").lower(),
            speech_server_url=_env("SPEECH_SERVER_URL", "").rstrip("/"),
            ocr_server_url=_env("OCR_SERVER_URL", "").rstrip("/"),
            wispr_api_key=secrets["WISPR_API_KEY"],
            google_vision_api_key=secrets["GOOGLE_VISION_API_KEY"],
            twilio_account_sid=_env("TWILIO_ACCOUNT_SID", ""),
            twilio_auth_token=secrets["TWILIO_AUTH_TOKEN"],
            twilio_whatsapp_from=_env("TWILIO_WHATSAPP_FROM", ""),
            twilio_call_from=_env("TWILIO_CALL_FROM", ""),
            public_url=_env("PUBLIC_URL", "").rstrip("/"),
            razorpay_key_id=_env("RAZORPAY_KEY_ID", ""),
            razorpay_key_secret=secrets["RAZORPAY_KEY_SECRET"],
            razorpay_webhook_secret=secrets["RAZORPAY_WEBHOOK_SECRET"],
            voice_timeout_seconds=_int("VOICE_TIMEOUT_SECONDS", 15, 3, 60),
            proposal_expiry_seconds=_int("PROPOSAL_EXPIRY_SECONDS", 300, 0, 3600),
            fingerprint_log_url=_env("FINGERPRINT_LOG_URL", "").rstrip("/"),
            log_level=_env("LOG_LEVEL", "info").lower(),
            gemini_api_key=secrets["GEMINI_API_KEY"],
            gemini_model=_env("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
            gemini_fallback_model=_env("GEMINI_FALLBACK_MODEL", DEFAULT_GEMINI_FALLBACK),
            notes_timeout_seconds=_int("NOTES_TIMEOUT_SECONDS", 30, 5, 120),
            notes_max_utterances=_int("NOTES_MAX_UTTERANCES", 2000, 10, 10000),
            webauthn_rp_id=_env("WEBAUTHN_RP_ID", "localhost"),
            webauthn_rp_name=_env("WEBAUTHN_RP_NAME", "Lekha Sakhi"),
            webauthn_origins=tuple(o.strip().rstrip("/") for o in _env("WEBAUTHN_ORIGINS", "").split(",")
                                   if o.strip()) or DEFAULT_WEBAUTHN_ORIGINS,
            android_package=_env("ANDROID_PACKAGE", DEFAULT_ANDROID_PACKAGE),
            android_cert_fingerprints=android_fingerprints(_env("ANDROID_CERT_FINGERPRINTS", "")),
            app_origins=tuple(o.strip().rstrip("/") for o in _env("APP_ORIGINS", "").split(",")
                              if o.strip()) or DEFAULT_APP_ORIGINS,
            dev_sign_in=_flag(os.getenv("DEV_SIGN_IN"), False),
            meeting_open_signatures=_int("MEETING_OPEN_SIGNATURES", 3, 1, 3),
            field_encryption_key=secrets["FIELD_ENCRYPTION_KEY"],
        )

    def passkey_origins(self) -> list[str]:
        """Every origin a passkey may come from: the site's addresses and the Android app's."""
        return [*self.webauthn_origins, *(android_origin(f) for f in self.android_cert_fingerprints)]

    def status(self, provider: str) -> str:
        if provider == "browser":
            return READY
        if provider == "sarvam":
            return READY if self.sarvam_api_key else KEY_NOT_SET
        if provider == "server":
            return READY if self.speech_server_url else NOT_RUNNING
        if provider == "wispr":
            return READY if self.wispr_api_key else KEY_NOT_SET
        if provider == "gemini":
            return READY if self.gemini_api_key else KEY_NOT_SET
        if provider == "ocr_server":
            return READY if self.ocr_server_url else NOT_RUNNING
        if provider == "google_vision":
            return READY if self.google_vision_api_key else KEY_NOT_SET
        if provider == "twilio_whatsapp":
            return READY if self.twilio_account_sid and self.twilio_auth_token and self.twilio_whatsapp_from else KEY_NOT_SET
        if provider == "twilio_call":
            return READY if self.twilio_account_sid and self.twilio_auth_token and self.twilio_call_from else KEY_NOT_SET
        if provider == "voice_note":       # a WhatsApp audio message: Twilio, Sarvam's voice, our address
            ready = self.status("twilio_whatsapp") == READY and self.sarvam_api_key and self.public_url
            return READY if ready else KEY_NOT_SET
        if provider == "razorpay":
            return READY if self.razorpay_key_id and self.razorpay_key_secret else KEY_NOT_SET
        return NOT_RUNNING

    def _first_ready(self, options: tuple[str, ...], fallback: str) -> str:
        return next((p for p in options if self.status(p) == READY), fallback)

    @property
    def llm_ready(self) -> bool:
        """`llm_extract` runs only when chosen (LLM_PROVIDER=gemini) and the key is set."""
        return self.llm_provider == "gemini" and self.status("gemini") == READY

    def _active(self, chosen: str, options: tuple[str, ...]) -> str:
        return chosen if chosen in options and self.status(chosen) == READY else "browser"

    def providers(self) -> dict:
        stt_options, tts_options = ("browser", "server", "sarvam"), ("browser", "sarvam")
        dictate_options = ("wispr", "sarvam")
        return {
            "stt": {"chosen": self.stt_provider, "active": self._active(self.stt_provider, stt_options),
                    "options": {p: self.status(p) for p in stt_options}},
            "tts": {"chosen": self.tts_provider, "active": self._active(self.tts_provider, tts_options),
                    "options": {p: self.status(p) for p in tts_options}},
            "dictate": {"chosen": "wispr", "active": next((p for p in dictate_options if self.status(p) == READY), "none"),
                        "options": {p: self.status(p) for p in dictate_options}},
            "llm_helper": {"chosen": self.llm_provider, "active": "gemini" if self.llm_ready else "none",
                           "options": {"gemini": self.status("gemini")}},
            "notes": {"chosen": "gemini" if self.gemini_api_key else "template",
                      "active": "gemini" if self.gemini_api_key else "template",
                      "model": self.gemini_model,
                      "fallback_model": self.gemini_fallback_model,
                      "options": {"gemini": self.status("gemini"), "template": READY}},
            # Passbook photos: our server first, then Google Vision; else only text the phone read.
            "ocr": self._service(("ocr_server", "google_vision"), "phone"),
            "whatsapp": self._service(("twilio_whatsapp",), "none"),
            "calls": self._service(("twilio_call",), "none"),
            "voice_notes": self._service(("voice_note",), "none"),
            # UPI: a Razorpay payment link that confirms itself, else the plain UPI link (her "haan").
            "upi": self._service(("razorpay",), "upi_link"),
        }

    def _service(self, options: tuple[str, ...], fallback: str) -> dict:
        active = self._first_ready(options, fallback)
        return {"chosen": options[0], "active": active, "options": {p: self.status(p) for p in options}}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """The settings, read once from the environment and the vault."""
    return Settings.from_env()
