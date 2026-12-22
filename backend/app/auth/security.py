import hmac
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from argon2 import PasswordHasher
from fastapi import Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Problem

from .models import OTP, Limit, Ticket, User

hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


def now() -> datetime:
    return datetime.now(UTC)


def digest(settings: Settings, value: str) -> str:
    return hmac.digest(
        settings.secret_key.get_secret_value().encode(), value.encode(), "sha256"
    ).hex()


def connection(request: Request) -> Iterator[Session]:
    with request.app.state.sessions(expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(connection)]


def guard(request: Request, db: DB) -> None:
    if request.method == "GET":
        return
    origin = str(request.app.state.settings.frontend_url).rstrip("/")
    if (
        request.headers.get("origin") != origin
        or request.headers.get("x-posterai") != "1"
    ):
        raise Problem(403, "csrf", "Request origin could not be verified.")
    ip = request.client.host if request.client else "unknown"
    endpoint = request.url.path.rsplit("/", 1)[-1]
    limit(
        db,
        request.app.state.settings,
        f"ip:{ip}:{endpoint}",
        {"login": 20, "register": 10}.get(endpoint, 30),
        900,
    )


def limit(
    db: Session, settings: Settings, key: str, maximum: int, seconds: int
) -> None:
    # Persist even when the subsequent credential check fails.
    timestamp = now()
    db.execute(delete(Limit).where(Limit.expires_at <= timestamp))
    db.execute(delete(Ticket).where(Ticket.expires_at <= timestamp))
    query = insert(Limit).values(
        key=digest(settings, key),
        expires_at=timestamp + timedelta(seconds=seconds),
        count=1,
    )
    count = db.scalar(
        query.on_conflict_do_update(
            index_elements=[Limit.key], set_={"count": Limit.count + 1}
        ).returning(Limit.count)
    )
    db.commit()
    if count > maximum:
        raise Problem(
            429, "rate_limit", "Too many requests. Please wait before trying again."
        )


def issue(db: Session, user: User, purpose: str, settings: Settings) -> str:
    code = f"{secrets.randbelow(1000000):06d}"
    timestamp = now()
    db.merge(
        OTP(
            user_id=user.id,
            purpose=purpose,
            digest=digest(settings, f"{user.id}:{purpose}:{code}"),
            created_at=timestamp,
            expires_at=timestamp + timedelta(minutes=5),
            attempts=0,
            used_at=None,
        )
    )
    return code


def consume(
    db: Session, email: str, purpose: str, code: str, settings: Settings
) -> User:
    user = db.scalar(select(User).filter_by(email=email).with_for_update())
    otp = db.get(OTP, (user.id, purpose)) if user else None
    invalid = Problem(
        400, "invalid_code", "Invalid or expired code. Request a new code if needed."
    )
    locked = Problem(
        429, "attempts_exhausted", "Too many incorrect codes. Request a new code."
    )
    if not user or not otp or otp.used_at or otp.expires_at <= now():
        raise invalid
    if otp.attempts >= 5:
        raise locked
    if not hmac.compare_digest(
        otp.digest, digest(settings, f"{user.id}:{purpose}:{code}")
    ):
        otp.attempts += 1
        db.commit()
        raise locked if otp.attempts >= 5 else invalid
    otp.used_at = now()
    return user


def cookie_name(settings: Settings, purpose: str) -> str:
    return ("__Host-" if settings.cookie_secure else "") + "posterai_" + purpose


def grant(
    db: Session, response: Response, user: User, settings: Settings, purpose: str
) -> None:
    token = secrets.token_urlsafe(32)
    seconds = 300 if purpose == "reset" else settings.session_seconds
    db.add(
        Ticket(
            digest=digest(settings, token),
            purpose=purpose,
            user_id=user.id,
            expires_at=now() + timedelta(seconds=seconds),
        )
    )
    db.commit()
    response.set_cookie(
        cookie_name(settings, purpose),
        token,
        max_age=seconds,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def authorize(db: Session, request: Request, purpose: str) -> tuple[User, Ticket]:
    settings = request.app.state.settings
    token = request.cookies.get(cookie_name(settings, purpose), "")
    key = digest(settings, token)
    # Lock the owner before rechecking the ticket so reset and login serialize.
    user = db.scalar(
        select(User)
        .where(
            User.id == select(Ticket.user_id).filter_by(digest=key).scalar_subquery()
        )
        .with_for_update()
    )
    ticket = db.get(Ticket, key) if user else None
    if (
        not user
        or not user.is_active
        or not user.email_verified
        or not ticket
        or ticket.purpose != purpose
        or ticket.expires_at <= now()
    ):
        raise Problem(
            401, "invalid_session", "Session expired or invalid. Please start again."
        )
    return user, ticket
