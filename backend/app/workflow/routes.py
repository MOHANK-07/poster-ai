from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from math import gcd
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from langgraph.checkpoint.postgres import PostgresSaver
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from app.auth.security import DB, guard, now
from app.business.models import Asset, Business
from app.business.routes import Store
from app.business.storage import Storage
from app.core.config import Settings
from app.core.errors import DATABASE_ERRORS, Problem, log_failure
from app.images import provider
from app.images.models import Render
from app.posters.models import Poster
from app.posters.routes import Current

from .graph import Nodes, build
from .models import Workflow
from .providers import ERRORS, Failure, configured

router = APIRouter(
    prefix="/api/posters/{poster_id}",
    tags=["Poster generation"],
    dependencies=[Depends(guard)],
)


# Best-effort detail for the local background worker. Other processes still see
# the durable job status. This map contains only opaque thread IDs and stage names.
_active_stages: dict[str, str] = {}


class Result(BaseModel):
    stage: str | None = None
    status: Literal["idle", "generating", "ready", "failed"] = "idle"
    revision: int = 0
    image_url: str | None = None
    error: str | None = None
    error_code: str | None = None
    retryable: bool = False
    retry_at: datetime | None = None


class Version(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)


QUOTA_ERRORS = {
    "quota",
    "openrouter_quota",
    "groq_text_quota",
    "groq_quota",
    "cloudflare_quota",
}
# Older rows can still contain the two provider codes from the prior routing.
LEGACY_PAIRS = {
    "fallback": ("Gemini", "Groq"),
    "freeai": ("OpenRouter", "FreeAI"),
    "groq_openrouter": ("Groq", "OpenRouter"),
    "groq_freeai": ("Groq", "FreeAI"),
    "vision": ("Primary", "Fallback"),
}
RETRYABLE_ERRORS = {
    "interrupted",
    "network",
    "timeout",
    "deadline",
    "validation",
    "style_validation",
    "provider",
    "screening_unavailable",
    "response",
    "rate",
    "workflow",
    "database",
    "storage",
    "invalid",
}


def cooldown(
    row: Workflow, code: str | None, retry_at: datetime | None
) -> datetime | None:
    if code == "cloudflare_quota":
        next_day = row.updated_at.astimezone(UTC).date() + timedelta(days=1)
        midnight = datetime.combine(next_day, datetime.min.time(), tzinfo=UTC)
        return max(midnight, retry_at) if retry_at is not None else midnight
    if retry_at is not None:
        return retry_at
    if code not in QUOTA_ERRORS:
        return None
    if row.failure == "quota":
        # Historically a bare quota was from the direct Gemini route.
        pacific = ZoneInfo("America/Los_Angeles")
        day = row.updated_at.astimezone(pacific).date() + timedelta(days=1)
        return datetime.combine(day, datetime.min.time(), tzinfo=pacific).astimezone(
            UTC
        )
    return row.updated_at + timedelta(days=1)


def view(row: Workflow | None, render: Render | None = None) -> Result:
    if not row:
        return Result()
    if render and render.status == "ready":
        return Result(
            status="ready",
            revision=row.revision,
            image_url=f"/api/posters/{row.poster_id}/image",
        )
    current = now()
    # Older posters may have a separate image job or saved text only.
    legacy_image = row.status == "approved" and render is not None
    status = render.status if legacy_image else row.status
    if status in {"review", "approved"}:
        return Result(revision=row.revision)
    if status == "generating":
        started = render.started_at if legacy_image else row.updated_at
        if current - started < timedelta(minutes=6):
            return Result(
                status="generating",
                revision=row.revision,
                stage=_active_stages.get(row.thread_id),
            )
        failure = "interrupted"
    elif legacy_image:
        failure = "image/" + (render.failure or "interrupted")
    else:
        failure = row.failure or "workflow"
    detail, _, timestamp = failure.partition("|")
    stage, _, code = detail.rpartition("/")
    retry_at = datetime.fromisoformat(timestamp) if timestamp else None
    if stage == "image" and code.startswith("accounts:"):
        # Keep both categories in storage, expose the final one in the existing API.
        code = code.rsplit(":", 1)[-1]
    message = ERRORS.get(code)
    if stage in {"image", "render", "storage", "reference"}:
        message = provider.MESSAGES.get(code, message)
    if stage == "image" and code == "quota":
        started = render.started_at if render else row.updated_at
        reset = datetime.combine(
            started.astimezone(UTC).date() + timedelta(days=1),
            datetime.min.time(),
            tzinfo=UTC,
        )
        retry_at = max(reset, retry_at) if retry_at else reset
    if code and ":" in code:
        kind, primary, secondary = code.split(":", 2)
        if kind == "cerebras":
            code = primary if primary == "cloudflare_quota" else secondary
            message = ERRORS.get(code)
        elif kind in LEGACY_PAIRS:
            first, last = LEGACY_PAIRS[kind]
            message = f"{first}: {ERRORS.get(primary, ERRORS['workflow'])} {last}: {ERRORS.get(secondary, ERRORS['workflow'])}"
            code = secondary
    blocked_until = cooldown(row, code, retry_at)
    waiting = blocked_until is not None and current < blocked_until
    labels = {
        "vision": "Reference analysis",
        "prompt": "Prompt engineering",
        "image": "Image generation",
        "render": "Poster rendering",
        "storage": "Saving the poster",
        "reference": "Preparing assets",
    }
    message = message or ERRORS["workflow"]
    if stage in labels:
        message = f"{labels[stage]}: {message}"
    return Result(
        status="failed",
        stage=stage if stage in labels else None,
        revision=row.revision,
        error=message,
        error_code=code,
        retry_at=blocked_until if waiting else None,
        retryable=not waiting
        and code
        in RETRYABLE_ERRORS
        | QUOTA_ERRORS
        | {
            "limited",
            "render",
            "logo",
            "reference",
            "configuration",
            "plan",
            "credentials",
            "model",
            "unavailable",
            "vision_request",
            "request",
            "refusal",
        },
    )


def brief(item: Poster) -> dict:
    width, height = item.width, item.height
    unit = gcd(width, height)
    orientation = (
        "square" if width == height else "portrait" if height > width else "landscape"
    )
    return {
        "instructions": item.user_instructions,
        "transcript": item.voice_transcription,
        **item.content.get(
            "_generation",
            {
                "brand_name": item.business_name,
                "branch": item.branch_name if item.branch_id else None,
            },
        ),
        "format": item.poster_format,
        "width": width,
        "height": height,
        "ratio": f"{width // unit}:{height // unit}",
        "orientation": orientation,
        "contacts": list(
            dict.fromkeys(f"{x['label']}: {x['value']}" for x in item.selected_contacts)
        ),
        "reserve_logo_space": item.include_logo,
    }


def record_failure(
    exc: Exception, thread: str, stage: str, image_model: str = ""
) -> str:
    service, code, status = "langgraph", "workflow", None
    if isinstance(exc, DATABASE_ERRORS):
        service = code = "database"
    elif isinstance(exc, Problem):
        service = code = "storage"
    elif isinstance(exc, provider.Failure):
        service = "pillow" if stage == "render" else "cloudflare"
        code = str(exc) if str(exc) in provider.MESSAGES else "provider"
        status = exc.status
    elif isinstance(exc, Failure):
        code = exc.code if exc.code in ERRORS or exc.code == "logo" else "workflow"
        status = exc.status
        service = (
            "storage" if code in {"reference", "logo", "storage"} else "cloudflare"
        )
    if isinstance(exc, provider.Failure) and exc.logged:
        if exc.primary:
            code = f"accounts:{exc.primary}:{code}"
    elif not isinstance(exc, Failure) or not exc.service:
        if stage == "image" and isinstance(exc, provider.Failure):
            log_failure(
                service,
                code,
                thread,
                status,
                stage,
                model=image_model
                if image_model in {provider.MODEL, provider.KLEIN_9B}
                else None,
                message=provider.MESSAGES[code],
            )
        else:
            log_failure(service, code, thread, status, stage)
    if isinstance(exc, Failure) and exc.primary:
        code = f"cerebras:{exc.primary.code}:{code}"
    failure = f"{stage}/{code}"
    if isinstance(exc, (Failure, provider.Failure)) and exc.retry_at is not None:
        failure += "|" + exc.retry_at.isoformat()
    return failure


def run(
    sessions: sessionmaker,
    settings: Settings,
    store: Storage,
    poster_id: int,
    thread: str,
    revision: int,
    owner: int,
) -> None:
    stage = "reference"

    def progress(name: str) -> None:
        nonlocal stage
        stage = name
        _active_stages[thread] = name

    match = {
        "poster_id": poster_id,
        "thread_id": thread,
        "revision": revision,
        "status": "generating",
    }
    try:
        with sessions() as db:
            row = db.scalar(
                select(Workflow).filter_by(**match).with_for_update(skip_locked=True)
            )
            if not row:
                return
            item = db.scalar(
                select(Poster)
                .join(Business, Business.id == Poster.business_id)
                .where(
                    Poster.id == poster_id,
                    Poster.user_id == owner,
                    Business.user_id == owner,
                )
            )
            if not item:
                return
            render = db.get(Render, poster_id, with_for_update=True)
            if not render or render.status != "generating":
                return
            assets = select(Asset.storage_key).filter_by(business_id=item.business_id)
            reference = (
                db.scalar(
                    assets.filter_by(kind="reference", id=item.reference_asset_id)
                )
                if item.reference_asset_id
                else None
            )
            logo = (
                db.scalar(assets.filter_by(kind="logo")) if item.include_logo else None
            )
            # ExitStack holds the staged PNG until both checkpoint and job commit.
            with ExitStack() as files:
                progress("reference")
                files.callback(_active_stages.pop, thread, None)

                def publish(png: bytes) -> str:
                    key = files.enter_context(store.change([], png))
                    if not key:
                        raise Failure("storage")
                    return key

                nodes = Nodes(
                    settings,
                    store,
                    thread,
                    provider.Cloudflare(settings, thread_id=thread),
                    publish,
                    reference,
                    logo,
                    progress,
                )
                with tracing_context(enabled=False):
                    saver = PostgresSaver(db.connection().connection.driver_connection)
                    result = build(nodes, saver).invoke(
                        {"brief": brief(item), "reference_id": item.reference_asset_id},
                        {"configurable": {"thread_id": thread}},
                        durability="sync",
                    )
                render.storage_key = result["image_key"]
                render.status = row.status = "ready"
                db.commit()
    except Exception as exc:  # noqa: BLE001 - sanitize all background task errors
        # Roll back graph writes and staged files first. Only fail this revision.
        failure = record_failure(exc, thread, stage, settings.cloudflare_image_model)
        try:
            with sessions() as db:
                changed = db.execute(
                    update(Workflow)
                    .filter_by(**match)
                    .values(status="failed", failure=failure)
                )
                if changed.rowcount:
                    db.execute(
                        update(Render)
                        .filter_by(poster_id=poster_id, status="generating")
                        .values(status="failed", failure=failure)
                    )
                db.commit()
        except DATABASE_ERRORS:
            log_failure("database", "database", thread, stage="save_failure")


@router.get("/workflow")
@router.get("/image-status")
def status(item: Current, db: DB) -> Result:
    return view(db.get(Workflow, item.id), db.get(Render, item.id))


@router.post("/generate-image", status_code=202)
def generate(
    item: Current,
    db: DB,
    store: Store,
    request: Request,
    tasks: BackgroundTasks,
    data: Version,
) -> Result:
    # Serialize first submissions even when the workflow row doesn't exist yet.
    stamp = db.scalar(
        select(Poster.updated_at).where(Poster.id == item.id).with_for_update()
    )
    if stamp != item.updated_at:
        raise Problem(409, "stale", "The draft changed. Reload before generating.")
    row = db.get(Workflow, item.id)
    render = db.get(Render, item.id)
    state = view(row, render)
    if state.status in {"generating", "ready"} or state.retry_at is not None:
        return state
    if data.revision != state.revision:
        raise Problem(409, "workflow_conflict", "Reload the poster before generating.")
    settings = request.app.state.settings
    if not settings.cloudflare_workers_free_confirmed:
        raise Problem(503, "plan", ERRORS["plan"])
    if not (
        configured(settings)
        and provider.configured(settings)
        and (item.reference_asset_id is None or configured(settings, vision=True))
    ):
        raise Problem(503, "configuration", ERRORS["configuration"])
    if row:
        row = db.scalar(
            select(Workflow)
            .filter_by(poster_id=item.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if not row:
            return Result(status="generating", revision=data.revision)
        if render:
            db.refresh(render)
        if (
            row.revision != data.revision
            or row.status == "ready"
            or (render and render.status == "ready")
        ):
            return view(row, render)
    else:
        row = Workflow(poster_id=item.id, thread_id=str(uuid4()), revision=0)
        db.add(row)
    row.revision += 1
    row.approved_at = None
    row.failure = None
    row.status = "generating"
    row.updated_at = now()
    db.flush()
    if not render:
        render = Render(poster_id=item.id)
        db.add(render)
    render.job = uuid4().hex
    render.started_at = now()
    render.status = "generating"
    render.failure = None
    db.commit()
    tasks.add_task(
        run,
        request.app.state.sessions,
        settings,
        store,
        item.id,
        row.thread_id,
        row.revision,
        item.user_id,
    )
    return view(row, render)
