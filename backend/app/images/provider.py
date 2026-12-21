import base64
import json
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from time import monotonic
from typing import Protocol

import httpx

from app.core.config import Settings

MESSAGES = {
    "unavailable": "Cloudflare artwork requires a configured Workers Free account.",
    "configuration": "Cloudflare artwork requires a configured Workers Free account.",
    "model": "The selected Cloudflare model is unavailable.",
    "network": "Could not connect to Cloudflare. Please try again later.",
    "render": "Poster layout or rendering failed.",
    "database": "The poster could not be saved to the database.",
    "quota": "Cloudflare’s daily free allocation is exhausted. Try again after 00:00 UTC.",
    "limited": "Cloudflare is rate limiting artwork requests. Wait a few minutes before retrying.",
    "credentials": "Cloudflare denied access. Check the account and Workers AI token permissions.",
    "reference": "The selected reference could not be processed. Check your business assets.",
    "timeout": "Image generation timed out. Try again later.",
    "provider": "The artwork service is unavailable. Try again later.",
    "invalid": "The artwork service returned an invalid or oversized image.",
    "logo": "The selected business logo is unavailable. Check your business assets.",
    "storage": "Private storage is unavailable. Check your assets and try again.",
    "interrupted": "Image generation was interrupted. Please try again.",
}


class Failure(Exception):
    def __init__(
        self, code: str, *, status: int | None = None, detail: str | None = None
    ):
        super().__init__(code)
        self.status = status
        self.detail = detail
        self.retry_at: datetime | None = None


MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
KLEIN_9B = "@cf/black-forest-labs/flux-2-klein-9b"
BASE_URL = "https://api.cloudflare.com/client/v4"


class Artwork(Protocol):
    supports_reference: bool

    def generate(
        self, prompt: str, size: tuple[int, int], reference: bytes | None = None
    ) -> bytes: ...


def configured(settings: Settings) -> bool:
    return bool(
        settings.cloudflare_workers_free_confirmed
        and settings.cloudflare_api_token
        and settings.cloudflare_account_id
        and re.fullmatch(
            "[0-9a-fA-F]{32}", settings.cloudflare_account_id.get_secret_value()
        )
        and settings.cloudflare_base_url.rstrip("/") == BASE_URL
        and settings.cloudflare_image_model in {MODEL, KLEIN_9B}
    )


def artwork_size(size: tuple[int, int]) -> tuple[int, int]:
    # Limit inference to roughly one megapixel. Pillow fits extreme ratios.
    w, h = size
    scale = min(1, 1024 / (w * h) ** 0.5, 1920 / max(size))

    def aligned(n: int) -> int:
        return max(256, min(1920, round(n * scale / 16) * 16))

    return aligned(w), aligned(h)


def retry_deadline(value: str | None, current: datetime) -> datetime | None:
    """Parse the Retry-After seconds or HTTP-date without storing the header."""
    if not value:
        return None
    try:
        value = value.strip()
        if re.fullmatch(r"[0-9]+", value):
            return current + timedelta(seconds=int(value))
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(current, date.astimezone(UTC))
    except (ValueError, TypeError, OverflowError):
        return None


def receive(response: httpx.Response, deadline: float) -> bytes:
    data = bytearray()
    for chunk in response.iter_bytes(65536):
        if monotonic() > deadline:
            raise Failure("timeout")
        if len(data) + len(chunk) > 18_000_000:
            raise Failure("invalid")
        data.extend(chunk)
    try:
        body = json.loads(data)
    except ValueError:
        if response.is_success:
            raise Failure("invalid") from None
        body = {}
    if not isinstance(body, dict):
        raise Failure("invalid")
    errors = body.get("errors") or []
    codes = (
        [
            str(e.get("code"))
            for e in errors
            if isinstance(e, dict) and re.fullmatch("[0-9]{1,7}", str(e.get("code")))
        ]
        if isinstance(errors, list)
        else []
    )

    def error(code):
        return Failure(code, status=response.status_code, detail=",".join(codes[:3]))

    if "3036" in codes:
        raise error("quota")
    if response.status_code in (404, 410) or "5035" in codes:
        raise error("model")
    if response.status_code in (408, 504):
        raise error("timeout")
    if response.status_code == 429 or "3040" in codes:
        raise error("limited")
    if response.status_code in (401, 403):
        raise error("credentials")
    if not response.is_success or errors or body.get("success") is False:
        raise error("provider")
    try:
        return base64.b64decode(body["result"]["image"], validate=True)
    except (KeyError, TypeError, ValueError):
        raise Failure("invalid") from None


class Cloudflare:
    supports_reference = True  # Both allowlisted Klein models accept input_image_0.

    def __init__(self, settings: Settings):
        self.settings = settings

    def generate(
        self, prompt: str, size: tuple[int, int], reference: bytes | None = None
    ) -> bytes:
        s = self.settings
        if not configured(s):
            raise Failure("configuration")
        account = s.cloudflare_account_id.get_secret_value()
        token = s.cloudflare_api_token.get_secret_value()
        width, height = artwork_size(size)
        files = {
            "prompt": (None, prompt),
            "width": (None, str(width)),
            "height": (None, str(height)),
        }
        if reference is not None:
            files["input_image_0"] = ("reference.png", reference, "image/png")
        try:
            # Direct transport keeps the account-bearing URL out of HTTPX request logs.
            with httpx.HTTPTransport(retries=0) as transport:
                request = httpx.Request(
                    "POST",
                    f"{BASE_URL}/accounts/{account}/ai/run/{s.cloudflare_image_model}",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept-Encoding": "identity",
                    },
                    files=files,
                    extensions={"timeout": httpx.Timeout(75, connect=5).as_dict()},
                )
                deadline = monotonic() + 90
                response = transport.handle_request(request)
                try:
                    try:
                        raw = receive(response, deadline)
                    except Failure as exc:
                        exc.status = response.status_code
                        if str(exc) in {"quota", "limited", "timeout", "provider"}:
                            exc.retry_at = retry_deadline(
                                response.headers.get("Retry-After"), datetime.now(UTC)
                            )
                        raise
                finally:
                    response.close()
        except httpx.TimeoutException:
            raise Failure("timeout") from None
        except httpx.HTTPError as exc:
            raise Failure("network", detail=type(exc).__name__) from None
        from .composition import decode

        try:
            decode(raw).close()
        except Failure as exc:
            exc.status = response.status_code
            raise
        return raw
