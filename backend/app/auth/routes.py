from datetime import timedelta

from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, UploadFile
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError

from app.business.storage import sanitized, storage
from app.core.errors import Problem, error

from . import mail
from .models import OTP, Ticket, User
from .schemas import (
    Address,
    Challenge,
    ChangePassword,
    Login,
    Message,
    Password,
    Profile,
    Registration,
)
from .security import (
    DB,
    authorize,
    consume,
    cookie_name,
    digest,
    dummy_hash,
    grant,
    guard,
    hasher,
    issue,
    limit,
    now,
)

router = APIRouter(
    prefix="/api/auth", tags=["Authentication"], dependencies=[Depends(guard)]
)


@router.post("/register", status_code=201)
def register(
    data: Registration, request: Request, response: Response, db: DB
) -> Message:
    settings = request.app.state.settings
    user = User(
        email=data.email,
        username=data.username.lower(),
        password_hash=hasher.hash(data.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) != "23505":
            raise
        raise Problem(
            409,
            "duplicate_identity",
            "Email or username already in use. Sign in or request another verification code.",
        ) from None
    code = issue(db, user, "verify", settings)
    mail.deliver(settings, user.email, "verify", code)
    revoke_browser(db, request, response)
    db.commit()
    return Message(message="Check your email for a verification code.")


def send_again(
    data: Address, request: Request, db: DB, tasks: BackgroundTasks, purpose: str
) -> Message:
    settings = request.app.state.settings
    key = f"{purpose}:{data.email}"
    limit(db, settings, "cooldown:" + key, 1, 60)
    limit(db, settings, "send:" + key, 5, 3600)
    user = db.scalar(select(User).filter_by(email=data.email).with_for_update())
    eligible = user and (
        not user.email_verified
        if purpose == "verify"
        else user.email_verified and user.is_active
    )
    if user and eligible:
        previous = db.get(OTP, (user.id, purpose))
        if not previous or previous.created_at <= now() - timedelta(minutes=1):
            code = issue(db, user, purpose, settings)
            db.commit()
            tasks.add_task(mail.deliver_private, settings, user.email, purpose, code)
    return Message(message="If your account is eligible, check your inbox for a code.")


@router.post("/resend-verification")
def resend(data: Address, request: Request, db: DB, tasks: BackgroundTasks) -> Message:
    return send_again(data, request, db, tasks, "verify")


@router.post("/forgot-password")
def forgot(data: Address, request: Request, db: DB, tasks: BackgroundTasks) -> Message:
    return send_again(data, request, db, tasks, "reset")


@router.post("/verify-email")
def verify_email(data: Challenge, request: Request, db: DB) -> Message:
    user = consume(db, data.email, "verify", data.otp, request.app.state.settings)
    user.is_active = user.email_verified = True
    db.commit()
    return Message(message="Email verified. You can now sign in.")


@router.post("/login")
def login(data: Login, request: Request, response: Response, db: DB) -> Profile:
    settings = request.app.state.settings
    identifier = data.identifier.lower()
    limit(db, settings, "login:" + identifier, 10, 900)
    user = db.scalar(
        select(User)
        .where(or_(User.username == identifier, User.email == identifier))
        .with_for_update()
    )
    try:
        hasher.verify(
            user.password_hash if user else dummy_hash, data.password.get_secret_value()
        )
    except VerifyMismatchError:
        user = None
    if not user:
        raise Problem(
            401, "invalid_credentials", "Incorrect email, username or password."
        )
    if not user.email_verified:
        raise Problem(403, "unverified", "Verify your email before signing in.")
    if not user.is_active:
        raise Problem(403, "inactive", "Account unavailable.")
    revoke_browser(db, request, response, replacing_session=True)
    grant(db, response, user, settings, "session")
    return Profile.model_validate(user, from_attributes=True)


@router.get("/me")
def me(request: Request, db: DB) -> Profile:
    user, _ = authorize(db, request, "session")
    return Profile.model_validate(user, from_attributes=True)


def clear(response: Response, request: Request, purpose: str) -> None:
    settings = request.app.state.settings
    response.delete_cookie(
        cookie_name(settings, purpose),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def revoke_browser(
    db: DB, request: Request, response: Response, *, replacing_session: bool = False
) -> None:
    """Revoke only the tickets presented by this browser, in the caller's transaction."""
    settings = request.app.state.settings
    for purpose in ("session", "reset"):
        token = request.cookies.get(cookie_name(settings, purpose))
        if token:
            db.execute(
                delete(Ticket).filter_by(
                    digest=digest(settings, token), purpose=purpose
                )
            )
        # Login overwrites the session cookie with the same name and scope.
        if purpose == "session" and replacing_session:
            continue
        if token or purpose == "session":
            clear(response, request, purpose)


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: DB) -> Message | Response:
    try:
        authorize(db, request, "session")
    except Problem as exc:
        if exc.code != "invalid_session":
            raise
        response = error(exc.status, exc.code, exc.message)
    revoke_browser(db, request, response)
    db.commit()
    if response.status_code == 401:
        return response
    return Message(message="Signed out.")


@router.post("/verify-otp")
def verify_reset(
    data: Challenge, request: Request, response: Response, db: DB
) -> Message:
    settings = request.app.state.settings
    user = consume(db, data.email, "reset", data.otp, settings)
    db.execute(delete(Ticket).filter_by(user_id=user.id, purpose="reset"))
    grant(db, response, user, settings, "reset")
    return Message(message="Code verified. Choose a new password.")


@router.post("/reset-password")
def reset(data: Password, request: Request, response: Response, db: DB) -> Message:
    user, _ = authorize(db, request, "reset")
    user.password_hash = hasher.hash(data.password.get_secret_value())
    db.execute(delete(Ticket).filter_by(user_id=user.id))
    db.execute(delete(OTP).filter_by(user_id=user.id, purpose="reset"))
    revoke_browser(db, request, response)
    db.commit()
    return Message(message="Password changed. Sign in with your new password.")


@router.post("/change-password")
def change_password(
    data: ChangePassword, request: Request, response: Response, db: DB
) -> Message:
    settings = request.app.state.settings
    user, _ = authorize(db, request, "session")
    try:
        hasher.verify(user.password_hash, data.current_password.get_secret_value())
    except VerifyMismatchError:
        raise Problem(400, "password", "Current password is incorrect.") from None
    if data.current_password == data.password:
        raise Problem(422, "password", "Choose a different new password.")
    user.password_hash = hasher.hash(data.password.get_secret_value())
    db.execute(delete(Ticket).filter_by(user_id=user.id))
    db.execute(delete(OTP).filter_by(user_id=user.id, purpose="reset"))
    grant(db, response, user, settings, "session")
    clear(response, request, "reset")
    return Message(message="Password updated. Other sessions have been signed out.")


@router.get("/photo")
def photo(request: Request, db: DB) -> Response:
    user, _ = authorize(db, request, "session")
    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if not user.photo_key:
        return Response(status_code=204, headers=headers)
    return Response(
        storage(request).read(user.photo_key), media_type="image/png", headers=headers
    )


@router.post("/photo", status_code=204)
def upload_photo(request: Request, db: DB, file: UploadFile) -> None:
    user, _ = authorize(db, request, "session")
    raw = sanitized(
        file, min(5 * 1024 * 1024, request.app.state.settings.asset_max_bytes)
    )
    with storage(request).change(
        [user.photo_key] if user.photo_key else [], raw
    ) as key:
        user.photo_key = key
        db.commit()


@router.delete("/photo", status_code=204)
def remove_photo(request: Request, db: DB) -> None:
    user, _ = authorize(db, request, "session")
    if user.photo_key:
        with storage(request).change([user.photo_key]):
            user.photo_key = None
            db.commit()
