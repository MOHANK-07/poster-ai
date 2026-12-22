"""Public API. No session, filesystem store, checkpoint saver or database."""

import asyncio
import base64
from collections import deque
from io import BytesIO
from math import gcd
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from langsmith import tracing_context
from pydantic import Field, ValidationError, model_validator
from starlette.datastructures import Headers

from app.business.schemas import BusinessIn
from app.business.storage import sanitized
from app.core.config import GenerationSettings
from app.core.errors import Problem, install_errors, log_failure
from app.images import provider
from app.posters.schemas import FORMATS, Input, Pixels, Text
from app.workflow import providers
from app.workflow.graph import Nodes, build

settings = GenerationSettings()
app = FastAPI(title="PosterAI", docs_url=None, redoc_url=None, openapi_url=None)
origin = str(settings.frontend_url).rstrip("/")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-PosterAI"],
)
install_errors(app)


class Business(BusinessIn):
    products: Text = ""
    promotion: Text = ""
    phone: str = Field(default="", max_length=254)
    branch: str = Field(default="", max_length=140)
    logo: str | None = None


class Brief(Input):
    instructions: str = Field(min_length=1, max_length=4000)
    format: Literal[
        "instagram_portrait",
        "instagram_square",
        "instagram_story",
        "whatsapp",
        "a4",
        "custom",
    ]
    width: Pixels
    height: Pixels
    business: Business | None = None
    reference: str | None = None

    @model_validator(mode="after")
    def dimensions(self):
        if self.width * self.height > 16_000_000 or (
            self.format != "custom"
            and FORMATS[self.format] != (self.width, self.height)
        ):
            raise ValueError("Invalid dimensions")
        return self

    def prompt(self):
        w, h = self.width, self.height
        unit = gcd(w, h)
        result = {
            "instructions": self.instructions,
            "transcript": "",
            "format": self.format,
            "width": w,
            "height": h,
            "ratio": f"{w // unit}:{h // unit}",
            "orientation": "square" if w == h else "portrait" if h > w else "landscape",
            "contacts": [],
            "reserve_logo_space": False,
        }
        if b := self.business:
            result.update(
                brand_name=b.name,
                reserve_logo_space=bool(b.logo),
                contacts=[
                    f"{key}: {val}"
                    for key, val in (
                        ("Phone", b.phone),
                        ("Email", b.email),
                        ("Website", b.website),
                    )
                    if val
                ],
            )
            for key in ("category", "description", "products", "promotion", "branch"):
                if value := getattr(b, key):
                    result[key] = value
            address = ", ".join(
                filter(None, [b.address, b.city, b.state, b.postal_code, b.country])
            )
            if address:
                result["address"] = address
        return result


def pixels(value: str | None) -> bytes | None:
    if value is None:
        return None
    header, _, encoded = value.partition(",")
    if header not in {
        "data:image/png;base64",
        "data:image/jpeg;base64",
        "data:image/webp;base64",
    }:
        raise Problem(422, "invalid_image", "Choose a PNG, JPEG or WebP image.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise Problem(422, "invalid_image", "The image could not be read.") from None
    upload = UploadFile(
        BytesIO(raw), filename="upload", headers=Headers({"content-type": header[5:-7]})
    )
    clean = sanitized(upload, limit)
    if len(clean) > limit:
        raise Problem(413, "size", "Reduce the image dimensions and try again.")
    return clean


def generate(body: bytearray) -> Response:
    try:
        data = Brief.model_validate_json(body)
    except (ValidationError, ValueError):
        raise Problem(
            422,
            "invalid_input",
            "Check your brief, business details and poster dimensions.",
        ) from None
    body.clear()
    reference = pixels(data.reference)
    logo = pixels(data.business.logo) if data.business else None
    data.reference = None
    if data.business:
        data.business.logo = None
    if not settings.cloudflare_workers_free_confirmed:
        raise Problem(503, "plan", providers.ERRORS["plan"])
    if not (
        providers.configured(settings)
        and provider.configured(settings)
        and (not reference or providers.configured(settings, vision=True))
    ):
        raise Problem(503, "configuration", providers.ERRORS["configuration"])
    trace = uuid4().hex
    stage = "reference"

    def progress(name: str):
        nonlocal stage
        stage = name

    try:
        nodes = Nodes(
            settings=settings,
            store=None,
            thread_id=trace,
            art=provider.Cloudflare(settings, thread_id=trace),
            publish=None,
            reference_key=None,
            logo_key=None,
            progress=progress,
        )
        nodes.reference = reference
        nodes.logo = logo
        with tracing_context(enabled=False):
            result = build(nodes, None).invoke({"brief": data.prompt()})
        return Response(
            result["png"],
            media_type="image/png",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": 'attachment; filename="poster.png"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    except (providers.Failure, provider.Failure) as exc:
        messages = (
            providers.ERRORS
            if isinstance(exc, providers.Failure)
            else provider.MESSAGES
        )
        code = str(exc) if str(exc) in messages else "provider"
        status = (
            429
            if code in {"quota", "cloudflare_quota", "limited", "rate"}
            else 504
            if code in {"timeout", "deadline"}
            else 502
        )
        log_failure("generation", code, trace, exc.status, stage)
        raise Problem(status, code, messages[code]) from None
    except Exception:  # noqa: BLE001 - never forward private provider errors
        log_failure("langgraph", "workflow", trace, stage=stage)
        raise Problem(502, "workflow", providers.ERRORS["workflow"]) from None


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "generation_configured": provider.configured(settings)
        and providers.configured(settings),
        "vision_configured": providers.configured(settings, vision=True),
    }


# Single Render worker. Keep only timestamps and a busy flag, never IPs or briefs.
limit = min(settings.asset_max_bytes, 5 * 1024 * 1024)
max_body = 2 * ((limit + 2) // 3 * 4) + 256 * 1024
starts: deque[float] = deque()
slot = asyncio.Lock()


@app.post("/api/generate")
async def poster(request: Request):
    headers = request.headers
    if headers.get("origin") != origin or headers.get("x-posterai") != "1":
        raise Problem(403, "origin", "Open PosterAI directly to generate a poster.")
    if headers.get("content-type", "").split(";")[0] != "application/json":
        raise Problem(415, "type", "Send a JSON brief.")
    length = headers.get("content-length", "")
    if not length.isdigit() or len(length) > 9 or int(length) > max_body:
        raise Problem(413, "size", "Use images up to 5 MB each.")
    now = monotonic()
    while starts and starts[0] <= now - 60:
        starts.popleft()
    if slot.locked() or len(starts) >= 6:
        raise Problem(429, "busy", "PosterAI is busy. Please wait a minute.")
    await slot.acquire()
    worker = None
    try:
        body = bytearray()
        async with asyncio.timeout(30):
            async for chunk in request.stream():
                if len(body) + len(chunk) > max_body:
                    raise Problem(413, "size", "Use images up to 5 MB each.")
                body.extend(chunk)
        starts.append(now)
        worker = asyncio.create_task(asyncio.to_thread(generate, body))

        # Do not admit a second memory-heavy job while a timed-out worker finishes.
        def finished(task):
            slot.release()
            if not task.cancelled():
                task.exception()

        worker.add_done_callback(finished)
        return await asyncio.wait_for(asyncio.shield(worker), 315)
    except TimeoutError:
        raise Problem(
            504, "timeout", "The request timed out. Please try again later."
        ) from None
    finally:
        if worker is None:
            slot.release()
