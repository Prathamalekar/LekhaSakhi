"""The Android app's page (https://localhost) may call the API; other sites may not."""
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app


def test_the_android_app_origin_may_call_the_api_and_no_other(fresh_db):
    with TestClient(create_app(Settings(database_url=fresh_db))) as c:
        ask = {"Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "authorization, content-type, idempotency-key"}
        ok = c.options("/api/v1/sessions/challenge", headers={"Origin": "https://localhost", **ask})
        assert ok.status_code == 200
        assert ok.headers["access-control-allow-origin"] == "https://localhost"
        assert "idempotency-key" in ok.headers["access-control-allow-headers"].lower()
        assert "access-control-allow-credentials" not in ok.headers

        other = c.options("/api/v1/sessions/challenge", headers={"Origin": "https://example.com", **ask})
        assert "access-control-allow-origin" not in other.headers

        health = c.get("/api/v1/health", headers={"Origin": "https://localhost"})
        assert health.headers["access-control-allow-origin"] == "https://localhost"


def test_app_origins_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("APP_ORIGINS", "https://localhost, http://localhost/")
    assert Settings.from_env().app_origins == ("https://localhost", "http://localhost")
    monkeypatch.delenv("APP_ORIGINS")
    assert Settings.from_env().app_origins == ("https://localhost",)


def test_a_crash_answers_in_the_one_shape_with_cors_headers(fresh_db):
    """Without CORS headers the phone reads a 500 as no network and says the wrong thing."""
    app = create_app(Settings(database_url=fresh_db))

    def boom():
        raise RuntimeError("a bug")

    app.add_api_route("/api/v1/boom", boom)
    app.router.routes.insert(0, app.router.routes.pop())   # ahead of the web app's catch-all
    with TestClient(app) as c:
        r = c.get("/api/v1/boom", headers={"Origin": "https://localhost"})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == "https://localhost"
    error = r.json()["error"]
    assert error["code"] == "server_error"
    assert error["speak"] and "a bug" not in r.text
