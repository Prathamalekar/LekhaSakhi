"""Settings: secrets from the environment, or from OpenBao when it is configured."""

import httpx
import pytest

from app.core import settings as settings_module
from app.core.settings import KEY_NOT_SET, READY, Settings, read_vault

SECRETS = ("DATABASE_URL", "SARVAM_API_KEY", "WISPR_API_KEY", "GEMINI_API_KEY")


@pytest.fixture
def clean_env(monkeypatch):
    for name in (*SECRETS, "OPENBAO_ADDR", "OPENBAO_TOKEN", "OPENBAO_SECRET_PATH"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


class FakeVault:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data or {}, error, []

    def __call__(self, url, headers, timeout):
        self.calls.append((url, headers))
        if self.error:
            raise self.error
        return httpx.Response(200, json={"data": {"data": self.data}}, request=httpx.Request("GET", url))


def test_no_keys_and_no_vault_means_key_not_set(clean_env):
    s = Settings.from_env()
    assert s.database_url == ""   # no fallback database: make_engine says DATABASE_URL is not set
    assert (s.status("gemini"), s.status("sarvam")) == (KEY_NOT_SET, KEY_NOT_SET)


def test_secrets_come_from_the_vault_when_it_is_configured(clean_env):
    vault = FakeVault({"GEMINI_API_KEY": "g-from-vault", "DATABASE_URL": "postgresql+psycopg://v/v",
                       "UNRELATED": "ignored"})
    clean_env.setattr(settings_module.httpx, "get", vault)
    clean_env.setenv("OPENBAO_ADDR", "http://bao:8200/")
    clean_env.setenv("OPENBAO_TOKEN", "t0ken")
    clean_env.setenv("SARVAM_API_KEY", "s-from-env")
    s = Settings.from_env()
    assert (s.gemini_api_key, s.database_url, s.sarvam_api_key) == ("g-from-vault", "postgresql+psycopg://v/v", "s-from-env")
    assert vault.calls == [("http://bao:8200/v1/secret/data/lekhasakhi", {"X-Vault-Token": "t0ken"})]
    assert s.status("gemini") == READY
    assert "g-from-vault" not in repr(s) and "postgresql" not in repr(s)


def test_an_unreachable_vault_is_key_not_set_never_a_crash(clean_env):
    clean_env.setattr(settings_module.httpx, "get", FakeVault(error=httpx.ConnectError("refused")))
    clean_env.setenv("OPENBAO_ADDR", "http://bao:8200")
    clean_env.setenv("OPENBAO_TOKEN", "t0ken")
    s = Settings.from_env()
    assert s.status("gemini") == KEY_NOT_SET and s.database_url == ""


def test_no_vault_call_without_an_address_and_token(clean_env):
    vault = FakeVault({"GEMINI_API_KEY": "x"})
    clean_env.setattr(settings_module.httpx, "get", vault)
    assert read_vault("", "token") == {} and read_vault("http://bao:8200", "") == {}
    assert vault.calls == []


def test_the_password_goes_beside_the_url():
    import secrets

    from sqlalchemy import make_url

    from app.core.settings import with_password

    word = secrets.token_hex(8)
    added = make_url(with_password("postgresql+psycopg://lekhasakhi@db:5432/lekhasakhi", word))
    assert added.password == word and added.host == "db" and added.database == "lekhasakhi"
    own = make_url("postgresql+psycopg://lekhasakhi@db/x").set(password=word).render_as_string(hide_password=False)
    assert with_password(own, secrets.token_hex(8)) == own          # a URL's own password wins
    assert with_password("postgresql+psycopg://lekhasakhi@db/x", "") == "postgresql+psycopg://lekhasakhi@db/x"
    assert with_password("", word) == ""                            # no URL stays no URL


def test_no_database_url_is_a_clear_refusal_not_a_passwordless_fallback():
    from app.core.database import make_engine, migrate

    for start in (make_engine, migrate):
        with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
            start("")


def test_prototype_services_say_key_not_set_until_their_keys_are_there():
    empty = Settings().providers()
    assert empty["ocr"]["active"] == "phone" and empty["ocr"]["options"]["google_vision"] == KEY_NOT_SET
    assert (empty["whatsapp"]["active"], empty["calls"]["active"], empty["upi"]["active"]) == ("none", "none", "upi_link")
    keys = Settings(google_vision_api_key="g", twilio_account_sid="AC1", twilio_auth_token="t",
                    twilio_whatsapp_from="whatsapp:+1", razorpay_key_id="rzp_test_1", razorpay_key_secret="s")
    on = keys.providers()
    assert (on["ocr"]["active"], on["whatsapp"]["active"], on["upi"]["active"]) == ("google_vision", "twilio_whatsapp", "razorpay")
    assert on["calls"]["active"] == "none"                     # a call needs its own from-number
    assert Settings(ocr_server_url="http://ocr", google_vision_api_key="g").providers()["ocr"]["active"] == "ocr_server"
    assert "tw-secret" not in repr(Settings(twilio_auth_token="tw-secret", razorpay_key_secret="tw-secret"))
