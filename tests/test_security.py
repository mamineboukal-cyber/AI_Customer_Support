"""Admin sign-in (app/core/auth.py), rate limits (app/core/limits.py) and the masking of personal
details (app/core/privacy.py). conftest.py signs every other test in and turns the limits
off; these tests undo that. No Gemini call."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.agent.respond as rag
from app.core.auth import create_token, require_admin
from app.core.limits import CHAT_RATE_LIMIT, limiter
from app.core.privacy import luhn_ok, mask_pii
from app.main import app

SECRET = "s" * 40
client = TestClient(app)


@pytest.fixture
def real_auth(monkeypatch):
    app.dependency_overrides.pop(require_admin, None)
    monkeypatch.setenv("ADMIN_USERNAME", "owner")
    monkeypatch.setenv("ADMIN_PASSWORD", "correct horse")
    monkeypatch.setenv("ADMIN_SECRET_KEY", SECRET)
    monkeypatch.delenv("ADMIN_TOKEN_HOURS", raising=False)


def login(username="owner", password="correct horse"):
    return client.post("/admin/login", data={"username": username, "password": password})


# --- sign-in


def test_the_right_password_gives_a_token_that_opens_the_admin_routes(real_auth, memory_db):
    response = login()
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"

    stats = client.get("/admin/stats",
                       headers={"Authorization": f"Bearer {body['access_token']}"})
    assert stats.status_code == 200


@pytest.mark.parametrize("username,password", [
    ("owner", "wrong"), ("someone", "correct horse"), ("", ""),
])
def test_a_wrong_name_or_password_is_a_401(real_auth, username, password):
    response = login(username, password)
    assert response.status_code in (401, 422)
    assert "access_token" not in response.json()


def test_admin_routes_need_a_token(real_auth):
    response = client.get("/admin/stats")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("token", [
    "not-a-jwt",
    create_token("owner", "another secret key of forty characters!!", timedelta(hours=1)),
    create_token("owner", SECRET, timedelta(hours=1), now=datetime.now(UTC) - timedelta(hours=2)),
    create_token("intruder", SECRET, timedelta(hours=1)),
])
def test_a_forged_expired_or_foreign_token_is_a_401(real_auth, token):
    response = client.get("/admin/stats", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


@pytest.mark.parametrize("missing", ["ADMIN_PASSWORD", "ADMIN_SECRET_KEY"])
def test_without_a_password_or_secret_the_admin_side_is_closed(real_auth, monkeypatch,
                                                               missing):
    monkeypatch.delenv(missing)
    assert login().status_code == 503
    token = create_token("owner", SECRET, timedelta(hours=1))
    response = client.get("/admin/stats", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503


def test_a_short_secret_key_counts_as_missing(real_auth, monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET_KEY", "short")
    assert login().status_code == 503


def test_the_chat_and_settings_stay_public(real_auth):
    assert client.get("/health").status_code == 200
    assert client.get("/admin/stats").status_code == 401


# --- rate limits


@pytest.fixture
def limits_on():
    limiter.enabled = True
    limiter.reset()
    yield
    limiter.reset()


def test_the_chat_route_has_a_rate_limit(limits_on, monkeypatch):
    seen = []

    def turn(message, session_id, visitor_id):
        seen.append(message)
        raise RuntimeError("stop here")

    monkeypatch.setattr("app.api.chat.chat_turn", turn)
    limit = int(CHAT_RATE_LIMIT.split("/")[0])
    quiet = TestClient(app, raise_server_exceptions=False)
    for _ in range(limit):
        assert quiet.post("/chat", json={"message": "hi"}).status_code == 500
    response = quiet.post("/chat", json={"message": "hi"})
    assert response.status_code == 429
    assert response.json()["detail"].startswith("too many requests")
    assert response.headers["Retry-After"] == "60"
    assert len(seen) == limit


def test_the_login_route_has_a_rate_limit(real_auth, limits_on):
    for _ in range(5):
        assert login(password="guess").status_code == 401
    assert login().status_code == 429


# --- personal details


@pytest.mark.parametrize("text,expected", [
    ("write to me at amine.b+shop@gmail.com please", "write to me at [email] please"),
    ("my number is 06 12 34 56 78", "my number is [phone]"),
    ("call +212 6-12-34-56-78", "call [phone]"),
    ("call 00212612345678 tonight", "call [phone] tonight"),
    ("fixe: 0522334455", "fixe: [phone]"),
    ("my uk number +44 20 7946 0958", "my uk number [phone]"),
    ("card 4111 1111 1111 1111 exp 12/28", "card [card] exp 12/28"),
    ("card 4111-1111-1111-1111", "card [card]"),
])
def test_personal_details_are_masked(text, expected):
    assert mask_pii(text) == expected


@pytest.mark.parametrize("text", [
    "How much is the X1? 499 MAD",
    "order 1234567890123 did not arrive",  # 13 digits, not a card number (Luhn)
    "delivery in 2-5 days, free above 500 MAD",
    "warranty 12 months, since 2025",
    "",
])
def test_ordinary_text_is_left_alone(text):
    assert mask_pii(text) == text


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


def test_the_model_sees_masked_text_and_the_database_keeps_it(memory_db, monkeypatch):
    seen = []

    def respond(question, history=None):
        seen.append((question, history))
        return rag.AnswerResult("Thanks, noted.")

    monkeypatch.setattr(rag, "respond", respond)
    first = rag.chat_turn("my email is amine@example.com")
    rag.chat_turn("and my phone 0612345678", first.session_id, first.visitor_id)

    assert seen[0] == ("my email is [email]", [])
    assert seen[1][0] == "and my phone [phone]"
    assert seen[1][1][0] == ("user", "my email is [email]")
    stored = [row[0] for row in memory_db.execute(
        "SELECT content FROM messages WHERE role = 'user' ORDER BY id")]
    assert stored == ["my email is amine@example.com", "and my phone 0612345678"]
