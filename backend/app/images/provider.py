import base64
import json
import logging
import re
from contextlib import closing
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from time import monotonic
from typing import Protocol

import httpx

from app.core.config import GenerationSettings as Settings
from app.core.errors import generation_logger

MESSAGES = {
    "unavailable": "Cloudflare artwork requires a configured Workers Free account.",
    "configuration": "Cloudflare artwork requires a configured Workers Free account.",
    "model": "The selected Cloudflare model is unavailable.",
    "network": "Could not connect to Cloudflare. Please try again later.",
    "render": "Poster layout or rendering failed.",
    "database": "The poster could not be saved to the database.",
    "quota": "Cloudflare’s daily free allocation is exhausted. Try again after 00:00 UTC.",
    "request": "The artwork request was rejected. Check your brief and image.",
    "refusal": "The artwork request was declined. Try a different idea or reference.",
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
        self.primary: Failure | None = None
        self.logged = False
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
        if response.is_success:
            raise Failure("invalid")
        body = {}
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

    if response.status_code in (401, 403):
        raise error("credentials")
    if "3036" in codes:
        raise error("quota")
    if response.status_code in (404, 410) or {"5035", "5028", "3042"}.intersection(
        codes
    ):
        raise error("model")
    # Explicit policy and payload rejections take precedence over transient statuses.
    if not response.is_success or errors or body.get("success") is False:
        reason = str(errors or body.get("error") or body.get("message") or "")
        if re.search(
            r"safety|content[ _-]?(filter|policy)|moderation|refusal|prompt refused|nsfw",
            reason,
            re.IGNORECASE,
        ):
            raise error("refusal")
        if re.search(
            r"(invalid|unknown|unsupported) model|model not found",
            reason,
            re.IGNORECASE,
        ):
            raise error("model")
        if (
            response.status_code in (400, 413, 415, 422)
            or "3006" in codes
            or re.search(
                r"(invalid|unsupported|malformed) (image|input|payload|request)",
                reason,
                re.IGNORECASE,
            )
        ):
            raise error("request")
    if response.status_code in (408, 504):
        raise error("timeout")
    if response.status_code == 429 or ("3040" in codes and response.is_success):
        raise error("limited")
    if not response.is_success or errors or body.get("success") is False:
        raise error("provider")
    try:
        return base64.b64decode(body["result"]["image"], validate=True)
    except (KeyError, TypeError, ValueError):
        raise Failure("invalid") from None


def fallback_configured(settings: Settings) -> bool:
    account = settings.cloudflare_fallback_account_id
    token = settings.cloudflare_fallback_api_token
    return bool(
        configured(settings)
        and account
        and token
        and re.fullmatch("[0-9a-fA-F]{32}", account.get_secret_value())
        and account.get_secret_value().lower()
        != settings.cloudflare_account_id.get_secret_value().lower()
        and re.fullmatch("[!-~]+", token.get_secret_value())
    )


def recoverable(error: Failure) -> bool:
    if (
        error.status is not None
        and 400 <= error.status < 500
        and error.status not in (408, 429)
    ):
        return False
    return (
        str(error) in {"timeout", "network"}
        or (str(error) == "limited" and error.status == 429)
        or (str(error) == "provider" and error.status in {500, 502, 503, 504})
    )


class Cloudflare:
    supports_reference = True

    def __init__(self, settings: Settings, *, thread_id: str | None = None):
        self.settings = settings
        self.thread_id = thread_id

    def _send(
        self, payload: bytes, content_type: str, *, fallback: bool
    ) -> tuple[bytes, int]:
        from .composition import decode

        s = self.settings
        account = (
            s.cloudflare_fallback_account_id if fallback else s.cloudflare_account_id
        )
        token = s.cloudflare_fallback_api_token if fallback else s.cloudflare_api_token
        if not account or not token:
            raise Failure("configuration")
        request = httpx.Request(
            "POST",
            f"{BASE_URL}/accounts/{account.get_secret_value()}/ai/run/{s.cloudflare_image_model}",
            headers={
                "Authorization": f"Bearer {token.get_secret_value()}",
                "Accept-Encoding": "identity",
                "Content-Type": content_type,
            },
            content=payload,
            extensions={"timeout": httpx.Timeout(75, connect=5).as_dict()},
        )
        deadline = monotonic() + 90
        status = None
        try:
            # Direct transport avoids logging account URLs or following redirects.
            with (
                httpx.HTTPTransport(retries=0) as transport,
                closing(transport.handle_request(request)) as response,
            ):
                status = response.status_code
                try:
                    raw = receive(response, deadline)
                    decode(raw).close()
                except Failure as exc:
                    exc.status = status
                    if str(exc) in {"quota", "limited", "timeout", "provider"}:
                        exc.retry_at = retry_deadline(
                            response.headers.get("Retry-After"), datetime.now(UTC)
                        )
                    raise
        except (httpx.TimeoutException, TimeoutError):
            raise Failure("timeout", status=status) from None
        except (
            httpx.NetworkError,
            httpx.RemoteProtocolError,
            httpx.ProxyError,
            ConnectionError,
        ):
            raise Failure("network", status=status) from None
        except httpx.HTTPError:
            raise Failure("invalid", status=status) from None
        return raw, status

    def _log(
        self, role: str, result: str, status: int | None, error: Failure | None = None
    ) -> None:
        if error:
            error.logged = True
        category = str(error) if error else "success"
        generation_logger.log(
            logging.WARNING if error else logging.INFO,
            json.dumps(
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "workflow_id": self.thread_id,
                    "service": "cloudflare",
                    "stage": "image",
                    "account_role": role,
                    "model": self.settings.cloudflare_image_model,
                    "http_status": status,
                    "category": category,
                    "message": MESSAGES.get(category),
                    "fallback_attempted": result != "skipped",
                    "fallback_result": result,
                }
            ),
        )

    def generate(
        self, prompt: str, size: tuple[int, int], reference: bytes | None = None
    ) -> bytes:
        if not configured(self.settings):
            raise Failure("configuration")
        width, height = artwork_size(size)
        files = {
            "prompt": (None, prompt),
            "width": (None, str(width)),
            "height": (None, str(height)),
        }
        if reference is not None:
            files["input_image_0"] = ("reference.png", reference, "image/png")
        # Encode once, including the boundary. Credentials never enter the body.
        form = httpx.Request("POST", BASE_URL, files=files)
        payload, content_type = form.read(), form.headers["Content-Type"]
        try:
            raw, status = self._send(payload, content_type, fallback=False)
        except Failure as primary:
            switch = recoverable(primary) and fallback_configured(self.settings)
            self._log(
                "primary", "starting" if switch else "skipped", primary.status, primary
            )
            if not switch:
                raise
            try:
                raw, status = self._send(payload, content_type, fallback=True)
            except Failure as secondary:
                secondary.primary = primary
                if primary.retry_at:
                    secondary.retry_at = max(
                        primary.retry_at, secondary.retry_at or primary.retry_at
                    )
                self._log("fallback", "failed", secondary.status, secondary)
                raise secondary from primary
            self._log("fallback", "success", status)
        else:
            self._log("primary", "skipped", status)
        return raw
