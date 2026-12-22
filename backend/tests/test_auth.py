from datetime import timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from app.auth import mail
from app.auth.models import OTP, Ticket, User
from app.auth.security import cookie_name, hasher, now
from app.core.errors import Problem
from tests.legacy_app import app, settings

PASSWORD = "Str0ng-example-password"
NEW = "Another-Password-234"
API = "/api/auth/"


def send(c, path, body):
    return c.post(API + path, json=body)


def signup(c):
    assert send(c, "register", c.register).status_code == 201
    return {"email": c.email, "otp": c.inbox.call_args.args[-1]}


def activate(c):
    code = signup(c)
    assert send(c, "verify-email", code).status_code == 200
    return code


def recovery(c):
    assert send(c, "forgot-password", {"email": c.email}).status_code == 200
    return {"email": c.email, "otp": c.inbox.call_args.args[-1]}


def test_registration_and_hashes(client):
    c = client
    code = signup(c)
    stored = c.db.scalar(select(User.password_hash).where(User.email == c.email))
    assert stored.startswith("$argon2id$") and hasher.verify(stored, PASSWORD)
    otp = c.db.execute(
        select(OTP.__table__).join(User).where(User.email == c.email)
    ).one()
    assert otp.digest != code["otp"] and len(otp.digest) == 64
    assert otp.expires_at - otp.created_at == timedelta(minutes=5)
    assert send(c, "login", c.login).status_code == 403


@pytest.mark.parametrize("field", ["email", "username"])
def test_duplicate(client, field):
    signup(client)
    data = dict(
        client.register,
        email="other" + client.email,
        username="other" + client.username,
    )
    data[field] = client.register[field].upper()
    assert send(client, "register", data).status_code == 409
    client.inbox.assert_called_once()


@pytest.mark.parametrize(
    "change",
    [
        {"username": "!"},
        {"email": "bad"},
        {"password": "short", "confirm_password": "short"},
        {"confirm_password": "wrong"},
        {"user_id": 1},
    ],
)
def test_input(client, change):
    r = send(client, "register", client.register | change)
    assert r.status_code == 422 and PASSWORD not in r.text and "error" in r.json()
    client.inbox.assert_not_called()


def test_verify_login_logout(client):
    c = client
    code = activate(c)
    assert send(c, "verify-email", code).status_code == 400
    assert send(c, "login", c.login | {"password": "wrong"}).status_code == 401
    for identifier in [c.username, c.email.upper()]:
        r = send(c, "login", c.login | {"identifier": identifier})
        assert r.status_code == 200
        assert (
            "HttpOnly" in r.headers["set-cookie"]
            and "SameSite=lax" in r.headers["set-cookie"]
        )
        assert c.get(API + "me").json() == {"username": c.username, "email": c.email}
        cookie = r.headers["set-cookie"].split(";")[0]
        assert send(c, "logout", {}).status_code == 200
        assert c.get(API + "me", headers={"cookie": cookie}).status_code == 401


@pytest.mark.parametrize("purpose", ["verify", "reset"])
@pytest.mark.parametrize("expired", [True, False])
def test_challenge_limits(client, purpose, expired):
    c = client
    if purpose == "reset":
        activate(c)
        code = recovery(c)
        path = "verify-otp"
    else:
        code = signup(c)
        path = "verify-email"
    if expired:
        c.db.execute(
            update(OTP)
            .where(
                OTP.user_id
                == select(User.id).filter_by(email=c.email).scalar_subquery()
            )
            .values(expires_at=now() - timedelta(seconds=1))
        )
        assert send(c, path, code).status_code == 400
    else:
        wrong = code | {"otp": str((int(code["otp"]) + 1) % 1000000).zfill(6)}
        for status in [400] * 4 + [429]:
            assert send(c, path, wrong).status_code == status
        assert send(c, path, code).status_code == 429


def test_reset_revokes_every_session(client):
    c = client
    activate(c)
    sessions = [
        send(c, "login", c.login).headers["set-cookie"].split(";")[0] for _ in range(2)
    ]
    code = recovery(c)
    assert send(c, "verify-otp", code).status_code == 200
    assert send(c, "verify-otp", code).status_code == 400
    reset = c.cookies.get(cookie_name(settings, "reset"))
    body = {"password": NEW, "confirm_password": NEW}
    assert send(c, "reset-password", body).status_code == 200
    for cookie in sessions:
        assert c.get(API + "me", headers={"cookie": cookie}).status_code == 401
    assert send(c, "verify-otp", code).status_code == 400
    c.cookies.set(cookie_name(settings, "reset"), reset)
    assert send(c, "reset-password", body).status_code == 401
    assert send(c, "login", c.login).status_code == 401
    assert send(c, "login", c.login | {"password": NEW}).status_code == 200


def test_generic_recovery_and_cooldown(client):
    activate(client)
    client.inbox.reset_mock()
    client.inbox.side_effect = Problem(503, "mail", "private")
    missing = send(client, "forgot-password", {"email": "missing" + client.email})
    result = send(client, "forgot-password", {"email": client.email})
    assert (
        result.status_code == missing.status_code == 200
        and result.json() == missing.json()
    )
    assert send(client, "forgot-password", {"email": client.email}).status_code == 429
    client.inbox.assert_called_once()


def test_resend(client):
    signup(client)
    send(client, "resend-verification", {"email": client.email})
    client.inbox.assert_called_once()
    assert (
        send(client, "resend-verification", {"email": client.email}).status_code == 429
    )


def test_session_and_csrf(client, monkeypatch):
    c = client
    assert c.get(API + "me").status_code == 401
    assert (
        send(
            c, "reset-password", {"password": NEW, "confirm_password": NEW}
        ).status_code
        == 401
    )
    assert (
        c.post(
            API + "login", json=c.login, headers={"Origin": "https://invalid.example"}
        ).status_code
        == 403
    )
    monkeypatch.setattr(settings, "cookie_secure", True)
    activate(c)
    assert "Secure" in send(c, "login", c.login).headers["set-cookie"]
    c.db.execute(
        update(Ticket)
        .where(
            Ticket.user_id == select(User.id).filter_by(email=c.email).scalar_subquery()
        )
        .values(expires_at=now())
    )
    assert c.get(API + "me").status_code == 401


def test_rate_limit(client):
    for _ in range(10):
        assert send(client, "login", client.login).status_code == 401
    assert send(client, "login", client.login).status_code == 429


def test_mail_failure_rolls_back(client):
    client.inbox.side_effect = Problem(503, "mail_unavailable", "Delivery failed")
    assert send(client, "register", client.register).status_code == 503
    assert client.db.scalar(select(User.id).filter_by(email=client.email)) is None


@pytest.mark.parametrize(
    "exc,status",
    [
        (OperationalError(None, None, Exception("private")), 503),
        (RuntimeError("private"), 500),
    ],
)
def test_failure(client, monkeypatch, exc, status):
    monkeypatch.setattr(app.state, "sessions", Mock(side_effect=exc))
    r = client.get(API + "me")
    assert r.status_code == status and "private" not in r.text and "error" in r.json()


def test_resend_replaces_challenge(client, monkeypatch):
    c = client
    monkeypatch.setattr("app.auth.security.secrets.randbelow", Mock(side_effect=[1, 2]))
    first = signup(c)
    c.db.execute(
        update(OTP)
        .where(
            OTP.user_id == select(User.id).filter_by(email=c.email).scalar_subquery()
        )
        .values(created_at=now() - timedelta(seconds=65))
    )
    assert send(c, "resend-verification", {"email": c.email}).status_code == 200
    assert c.inbox.call_count == 2
    assert send(c, "verify-email", first).status_code == 400
    assert (
        send(c, "verify-email", first | {"otp": c.inbox.call_args.args[-1]}).status_code
        == 200
    )


def test_reset_scope_and_expiry(client):
    activate(client)
    code = recovery(client)
    assert send(client, "verify-email", code).status_code == 400
    assert send(client, "verify-otp", code).status_code == 200
    assert client.get(API + "me").status_code == 401
    client.db.execute(
        update(Ticket)
        .where(
            Ticket.user_id
            == select(User.id).filter_by(email=client.email).scalar_subquery()
        )
        .values(expires_at=now())
    )
    assert (
        send(
            client, "reset-password", {"password": NEW, "confirm_password": NEW}
        ).status_code
        == 401
    )


def test_missing_csrf_header(client):
    del client.headers["X-PosterAI"]
    assert send(client, "register", client.register).status_code == 403
    client.inbox.assert_not_called()


@pytest.mark.parametrize("method", ["starttls", "ssl"])
def test_smtp_transport(monkeypatch, method):
    from unittest.mock import MagicMock

    transport = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP", transport)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", transport)
    config = settings.model_copy(
        update={
            "smtp_host": "smtp.example.com",
            "smtp_tls": method,
            "email_from": "sender@example.com",
            "smtp_username": None,
            "smtp_password": None,
        }
    )
    mail.deliver(config, "recipient@example.com", "verify", "000001")
    smtp = transport.return_value
    assert smtp.starttls.called == (method == "starttls")
    message = smtp.send_message.call_args.args[0]
    assert message["To"] == "recipient@example.com"
    assert "000001" in message.get_content()


def test_change_password(client):
    c = client
    activate(c)
    assert send(c, "login", c.login).is_success
    data = {"current_password": "wrong", "password": NEW, "confirm_password": NEW}
    assert send(c, "change-password", data).status_code == 400
    assert send(c, "change-password", data | {"current_password": PASSWORD}).is_success
    assert c.get(API + "me").is_success
    assert send(c, "logout", {}).is_success
    assert send(c, "login", c.login).status_code == 401
    assert send(c, "login", c.login | {"password": NEW}).is_success


def test_browser_switch_replaces_presented_tickets_only(client):
    c = client
    activate(c)
    second = {"email": "b" + c.email, "username": "b" + c.username}
    assert send(c, "register", c.register | second).is_success
    assert send(
        c, "verify-email", {"email": second["email"], "otp": c.inbox.call_args.args[-1]}
    ).is_success

    def login_as(email):
        result = send(c, "login", c.login | {"identifier": email})
        assert result.json()["email"] == email
        return result.headers["set-cookie"].split(";")[0]

    def me(cookie):
        return c.get(API + "me", headers={"cookie": cookie})

    separate = login_as(c.email)
    c.cookies.clear()
    first = login_as(c.email)
    assert send(c, "verify-otp", recovery(c)).is_success
    reset = c.cookies.get(cookie_name(settings, "reset"))
    assert (
        send(
            c, "login", {"identifier": second["email"], "password": "wrong"}
        ).status_code
        == 401
    )
    assert me(first).is_success
    other = login_as(second["email"])
    assert me(first).status_code == 401
    assert me(separate).json()["email"] == c.email
    assert c.cookies.get(cookie_name(settings, "reset")) is None
    assert (
        c.post(
            API + "reset-password",
            headers={"cookie": cookie_name(settings, "reset") + "=" + reset},
            json={"password": NEW, "confirm_password": NEW},
        ).status_code
        == 401
    )
    assert c.get(API + "me").json()["email"] == second["email"]
    assert send(c, "logout", {}).is_success
    assert me(other).status_code == 401
    assert c.cookies.get(cookie_name(settings, "session")) is None
    login_as(c.email)
    assert c.get(API + "me").json()["email"] == c.email


def test_register_while_signed_in_requires_new_login(client):
    c = client
    activate(c)
    session = send(c, "login", c.login).headers["set-cookie"].split(";")[0]
    assert send(
        c,
        "register",
        c.register | {"email": "b" + c.email, "username": "b" + c.username},
    ).is_success
    assert c.get(API + "me").status_code == 401
    assert c.get(API + "me", headers={"cookie": session}).status_code == 401


def test_invalid_logout_clears_cookie(client):
    name = cookie_name(settings, "session")
    result = client.post(API + "logout", headers={"cookie": name + "=invalid"}, json={})
    assert result.status_code == 401
    header = result.headers["set-cookie"]
    assert name in header and "Max-Age=0" in header and "Path=/" in header
