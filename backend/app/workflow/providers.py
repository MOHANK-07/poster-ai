"""Workers AI first, with one optional Cerebras attempt per language node."""

import base64
import json
import logging
import re
from contextlib import closing
from datetime import UTC, datetime
from io import BytesIO
from time import monotonic

import httpx
from PIL import Image

from app.core.config import GenerationSettings as Settings
from app.core.errors import generation_logger
from app.images.provider import BASE_URL, retry_deadline

TEXT_MODEL = "@cf/openai/gpt-oss-120b"
VISION_MODEL = "@cf/qwen/qwen3.8-27b"
CEREBRAS_URL = "https://api.cerebras.ai/v1/chat/completions"
CEREBRAS_TEXT = "gpt-oss-120b"
CEREBRAS_VISION = "qwen-3.8-27b"
# Documented Workers AI codes only. Arbitrary response data stays out of logs.
KNOWN_CODES = {"3006", "3007", "3008", "3036", "3040", "3042", "5028", "5035"}

ERRORS = {
    "configuration": "The provider key, endpoint or model is not configured correctly. Contact the administrator.",
    "cloudflare_quota": "Cloudflare’s shared daily free allocation is exhausted. Try again after 00:00 UTC.",
    "plan": "Free-plan access must be confirmed by the administrator before using this service.",
    "refusal": "The provider declined this request under its safety policy. Review the brief and any reference.",
    "credentials": "The content provider rejected the service credentials or permissions.",
    "unavailable": "The configured model is unavailable for this account. Contact the administrator.",
    "rate": "The free model is busy. Wait a moment before retrying.",
    "request": "The provider rejected the generation request. Contact the administrator if this persists.",
    "deadline": "The provider reported a gateway deadline timeout. Please try again later.",
    "parameter": "The provider rejected a generation parameter. Contact the administrator.",
    "schema": "The provider rejected the output schema. Contact the administrator.",
    "style_validation": "The AI returned invalid visual details for the reference image. Please try again.",
    "validation": "Generated content failed PosterAI’s field checks. Please try again.",
    "provider": "Content generation is temporarily unavailable. Please try again later.",
    "screening_unavailable": "Safety screening was unavailable. Please retry later.",
    "vision_request": "Cloudflare rejected the reference-image request. Check the image format and size or choose a different reference.",
    "groq_quota": "Groq’s free allowance may be exhausted. Try again after the allowance resets.",
    "timeout": "Content generation timed out. Please try again.",
    "network": "Could not connect to the content provider. Please try again later.",
    "groq_text_quota": "Groq’s free text allowance may be exhausted. Try again after the allowance resets.",
    "openrouter_quota": "OpenRouter’s free allowance may be exhausted. Try again after the allowance resets.",
    "quota": "The free allowance may be exhausted. Wait for the provider quota to reset.",
    "response": "The model returned an invalid response. Please try again.",
    "workflow": "The content workflow could not finish. Please try again.",
    "storage": "Private poster storage is unavailable. Please try again later.",
    "database": "The content workflow could not access the database. Please try again later.",
    "invalid": "The model could not produce verified copy. Clarify your instructions and try again.",
    "reference": "The reference is missing, invalid or too large. Check your business assets.",
    "interrupted": "Generation was interrupted. Start a new attempt when ready.",
}


class Failure(Exception):
    def __init__(self, code: str, status: int | None = None, stage: str | None = None):
        self.primary: Failure | None = None
        self.provider_code: str | None = None
        self.retry_at: datetime | None = None
        self.service: str | None = None
        self.status = status
        self.stage = stage
        self.code = code
        super().__init__(code)


def classify(
    status: int, details: object, code: str | None, *, vision: bool = False
) -> Failure:
    if status in {401, 403}:
        category = "credentials"
    elif status in {402, 404, 410} or code in {"3042", "5028", "5035"}:
        category = "unavailable"
    elif code == "3036":
        category = "cloudflare_quota"
    elif status == 429 or code == "3040":
        category = "rate"
    elif status == 504:
        category = "deadline"
    elif status == 408 or code in {"3007", "3008"}:
        category = "timeout"
    elif status in {400, 413, 415, 422} or code == "3006":
        reason = str(details).casefold()
        if re.search(r"safety|content.filter|moderation|refusal", reason):
            category = "refusal"
        elif re.search(r"invalid.*schema|unsupported.*schema", reason):
            category = "schema"
        elif "unsupported parameter" in reason:
            category = "parameter"
        else:
            category = "vision_request" if vision else "request"
    else:
        category = "provider"
    failure = Failure(category, status)
    failure.provider_code = code
    return failure


def error_code(details: object) -> str | None:
    if isinstance(details, list):
        for item in details:
            if code := error_code(item):
                return code
    if isinstance(details, dict):
        code = str(details.get("code"))
        if code in KNOWN_CODES:
            return code
    return None


def reference_png(image: bytes, limit: int) -> bytes:
    # The graph has already sanitized the upload. Bound the inline payload
    # again before inference, including base64 expansion.
    if len(image) > limit:
        raise Failure("reference")
    try:
        with Image.open(BytesIO(image), formats=["PNG"]) as source:
            if source.width * source.height > 12_000_000 or source.is_animated:
                raise Failure("reference")
            source.load()
            source.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            source.info.clear()
            out = BytesIO()
            source.save(out, "PNG")
            if out.tell() > min(limit, 2_900_000):
                raise Failure("reference")
            return out.getvalue()
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        OverflowError,
        EOFError,
    ):
        raise Failure("reference") from None


def configured(settings: Settings, *, vision: bool = False) -> bool:
    return bool(
        settings.cloudflare_workers_free_confirmed
        and settings.cloudflare_api_token
        and settings.cloudflare_account_id
        and re.fullmatch(
            "[0-9a-fA-F]{32}", settings.cloudflare_account_id.get_secret_value()
        )
        and settings.cloudflare_base_url.rstrip("/") == BASE_URL
        and (
            settings.cloudflare_vision_model == VISION_MODEL
            if vision
            else settings.cloudflare_text_model == TEXT_MODEL
        )
    )


def chat(
    settings: Settings,
    prompt: str,
    data: str,
    image: bytes | None,
    model: str,
    *,
    fallback: bool,
) -> tuple[str, dict[str, int]]:
    if not settings.cloudflare_workers_free_confirmed:
        raise Failure("plan")
    if not configured(settings, vision=image is not None):
        raise Failure("configuration")

    content = data
    if image is not None:
        content = [
            {"type": "text", "text": data},
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/png;base64,"
                    + base64.b64encode(image).decode("ascii")
                },
            },
        ]
    if fallback:
        if not settings.cerebras_api_key:
            raise Failure("configuration")
        token = settings.cerebras_api_key.get_secret_value()
        url = CEREBRAS_URL
        limits = {
            "model": model,
            "max_completion_tokens": 1536 if image else 2048,
            "reasoning_effort": "low",
        }
    else:
        token = settings.cloudflare_api_token.get_secret_value()
        account = settings.cloudflare_account_id.get_secret_value()
        url = f"{BASE_URL}/accounts/{account}/ai/run/{model}"
        if image is not None:
            limits = {"max_completion_tokens": 4096, "reasoning_effort": "low"}
        else:
            limits = {"max_tokens": 4096}
    request = httpx.Request(
        "POST",
        url,
        headers={"Authorization": f"Bearer {token}", "Accept-Encoding": "identity"},
        json={
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": content},
            ],
            **limits,
            "stream": False,
        },
        extensions={"timeout": httpx.Timeout(35, connect=5).as_dict()},
    )
    deadline = monotonic() + 45
    # Direct transport avoids client URL logging and enables no retries or redirects.
    with (
        httpx.HTTPTransport(retries=0) as transport,
        closing(transport.handle_request(request)) as response,
    ):
        status = response.status_code
        raw = bytearray()
        for chunk in response.iter_bytes(65536):
            if monotonic() > deadline:
                raise Failure("timeout", status)
            if len(raw) + len(chunk) > 1_000_000:
                if not response.is_success:
                    raise classify(status, None, None, vision=image is not None)
                raise Failure("response", status)
            raw.extend(chunk)
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        errors = (
            (payload.get("errors") or payload.get("error"))
            if isinstance(payload, dict)
            else None
        )
        if (
            not response.is_success
            or errors
            or (isinstance(payload, dict) and payload.get("success") is False)
        ):
            failure = classify(
                status,
                errors,
                None if fallback else error_code(errors),
                vision=image is not None,
            )
            if failure.code in {
                "rate",
                "cloudflare_quota",
                "provider",
                "deadline",
                "timeout",
            }:
                failure.retry_at = retry_deadline(
                    response.headers.get("Retry-After"), datetime.now(UTC)
                )
            raise failure

    if not isinstance(payload, dict):
        raise Failure("response", status)
    result = payload if fallback else payload.get("result")
    if not isinstance(result, dict) or (fallback and "choices" not in result):
        raise Failure("response", status)
    try:
        return parse_result(result, status, settings)
    except (TypeError, KeyError, IndexError, AttributeError) as exc:
        raise Failure("response", status) from exc


def parse_result(
    result: dict, status: int, settings: Settings
) -> tuple[str, dict[str, int]]:
    if "choices" in result:
        choice = result["choices"][0]
        message = choice["message"]
        finish = choice.get("finish_reason")
        if finish == "content_filter" or message.get("refusal"):
            raise Failure("refusal", status)
        if finish != "stop":
            raise Failure("response", status)
        value = message["content"]
    else:
        # Some model run responses expose the generated value directly.
        finish = result.get("finish_reason")
        if finish == "content_filter":
            raise Failure("refusal", status)
        if finish not in {None, "stop"}:
            raise Failure("response", status)
        value = result["response"]
    if (
        not isinstance(value, str)
        or not value.strip()
        or value.lstrip().startswith(("{", "[", "```"))
        or re.search(
            r"<(?:think|analysis)>|[\x00-\x08\x0b\x0c\x0e-\x1f]", value, re.IGNORECASE
        )
        or len(value) > 65_536
        or any(
            secret and secret.get_secret_value() in value
            for secret in (
                settings.cloudflare_api_token,
                settings.cloudflare_account_id,
                settings.cerebras_api_key,
            )
        )
    ):
        raise Failure("response", status)
    usage = result.get("usage")
    tokens = {
        key: usage[key]
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        if isinstance(usage, dict) and type(usage.get(key)) is int and usage[key] >= 0
    }
    return value, tokens


def recoverable(failure: Failure) -> bool:
    if failure.status in {400, 401, 402, 403, 404, 410, 413, 415, 422}:
        return False
    return failure.code in {
        "rate",
        "timeout",
        "network",
        "deadline",
        "response",
        "cloudflare_quota",
    } or (failure.code == "provider" and failure.status in {500, 502, 503, 504})


def complete(
    settings: Settings,
    prompt: str,
    inputs: dict,
    image: bytes | None = None,
    *,
    thread_id: str,
) -> str:
    stage = "vision" if image is not None else "prompt"
    if image is not None:
        image = reference_png(image, settings.asset_max_bytes)
    data = json.dumps(inputs, ensure_ascii=False)
    primary_model = VISION_MODEL if image else TEXT_MODEL
    fallback_model = CEREBRAS_VISION if image else CEREBRAS_TEXT

    def attempt(model: str, primary: Failure | None = None) -> str:
        fallback = primary is not None
        service = "cerebras" if fallback else "cloudflare"
        started = monotonic()
        failure = None
        usage = {}
        try:
            raw, usage = chat(settings, prompt, data, image, model, fallback=fallback)
            return raw.strip()
        except Failure as exc:
            failure = exc
        except (httpx.TimeoutException, TimeoutError) as exc:
            failure = Failure("timeout")
            failure.__cause__ = exc
        except (httpx.TransportError, ConnectionError) as exc:
            failure = Failure("network")
            failure.__cause__ = exc
        except Exception as exc:  # noqa: BLE001 - sanitize unexpected errors without retrying
            failure = Failure("workflow")
            failure.__cause__ = exc
        finally:
            switching = bool(
                not fallback
                and failure
                and recoverable(failure)
                and settings.cerebras_api_key
            )
            event = {
                "duration_ms": round((monotonic() - started) * 1000),
                "exception_type": type(failure.__cause__ or failure).__name__
                if failure
                else None,
                "provider_code": failure.provider_code if failure else None,
                "message": ERRORS[failure.code] if failure else None,
                **({"usage": usage} if usage else {}),
                "has_image": bool(image),
                "prompt_bytes": len(prompt.encode()),
                "input_bytes": len(data.encode()),
                "timestamp": datetime.now(UTC).isoformat(),
                "service": service,
                "model": model,
                "workflow_id": thread_id,
                "stage": stage,
                "category": failure.code if failure else "success",
                "http_status": failure.status if failure else 200,
                "fallback_attempted": fallback or switching,
                "fallback_provider": "cerebras" if fallback or switching else None,
                "fallback_model": fallback_model if fallback or switching else None,
                "fallback_result": ("failed" if failure else "success")
                if fallback
                else ("starting" if switching else "skipped"),
            }
            generation_logger.log(
                logging.WARNING if failure else logging.INFO, json.dumps(event)
            )
        failure.service = service
        failure.stage = stage
        failure.primary = primary
        if primary and primary.retry_at:
            failure.retry_at = max(
                primary.retry_at, failure.retry_at or primary.retry_at
            )
        raise failure

    try:
        return attempt(primary_model)
    except Failure as primary:
        if not settings.cerebras_api_key or not recoverable(primary):
            raise
        return attempt(fallback_model, primary)
