from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.security import DB, guard
from app.business.models import Asset, Branch, Business, Contact
from app.business.routes import Owner, Store, child, owned
from app.business.storage import sanitized
from app.core.errors import Problem
from app.images.models import Render, render_keys
from app.workflow.models import Workflow

from .models import Poster
from .schemas import Content, Create, Draft, Edit, Summary

router = APIRouter(
    prefix="/api/posters", tags=["Poster drafts"], dependencies=[Depends(guard)]
)


def invalid() -> Problem:
    return Problem(
        422,
        "invalid_selection",
        "Check your business, branch, contacts and image selections.",
    )


def snapshot(
    db: Session, business: Business, branch: Branch | None, data: Create
) -> list[dict]:
    rows = db.scalars(
        select(Contact).where(
            Contact.business_id == business.id,
            Contact.id.in_(data.selected_contact_ids),
        )
    )
    contacts = {row.id: row for row in rows}
    result = []
    for key in data.selected_contact_ids:
        contact = contacts.get(key)
        if not contact or contact.branch_id not in (None, data.branch_id):
            raise invalid()
        result.append(
            {
                "id": contact.id,
                "label": contact.label or contact.type.title(),
                "value": contact.value,
            }
        )
    for enabled, label, value in (
        (data.include_business_email, "Business email", business.email),
        (data.include_branch_email, "Branch email", branch.email if branch else None),
        (data.include_website, "Website", business.website),
    ):
        if enabled:
            if not value:
                raise invalid()
            result.append({"id": None, "label": label, "value": value})
    return result


def prepare(db: Session, user: int, data: Create) -> Poster:
    business = owned(data.business_id, user, db)
    if data.include_company_info is not None:
        enabled = data.include_company_info
        if data.branch_id or (
            not business.is_default
            and db.scalar(
                select(Business.id)
                .where(Business.user_id == user, Business.id != business.id)
                .limit(1)
            )
        ):
            raise Problem(
                422,
                "default_business",
                "Check your default business and reload Workspace.",
            )
        selected = []
        if enabled:
            for kind in ("phone", "email"):
                if kind == "email" and business.email:
                    continue
                key = db.scalar(
                    select(Contact.id)
                    .filter_by(business_id=business.id, branch_id=None, type=kind)
                    .order_by(Contact.is_primary.desc(), Contact.id)
                    .limit(1)
                )
                if key:
                    selected.append(key)
        data = data.model_copy(
            update={
                "include_business_name": enabled,
                "include_description": enabled,
                "include_address": enabled,
                "include_business_email": enabled and bool(business.email),
                "include_branch_email": False,
                "include_website": False,
                "selected_contact_ids": selected,
                "include_logo": enabled
                and bool(
                    db.scalar(
                        select(Asset.id).filter_by(business_id=business.id, kind="logo")
                    )
                ),
            }
        )
    branch = child(db, business, Branch, data.branch_id) if data.branch_id else None
    if (
        data.reference_asset_id
        and child(db, business, Asset, data.reference_asset_id).kind != "reference"
    ):
        raise invalid()
    if data.include_logo and not db.scalar(
        select(Asset.id).filter_by(business_id=business.id, kind="logo")
    ):
        raise invalid()
    contacts = snapshot(db, business, branch, data)
    content = Content(
        brand_name=business.name,
        contact_details="\n".join(
            f"{entry['label']}: {entry['value']}" for entry in contacts
        ),
    )
    # Keep the generation snapshot separate from editable manual fields.
    context = {}
    if data.include_company_info and business.category:
        context["category"] = business.category
    if data.include_business_name:
        context["brand_name"] = business.name
    if branch and data.include_branch_name:
        context["branch"] = branch.name
    if data.include_description and business.description:
        context["description"] = business.description
    if data.include_address:
        address = ", ".join(
            filter(
                None,
                [
                    business.address,
                    business.city,
                    business.state,
                    business.postal_code,
                    business.country,
                ],
            )
        )
        if address:
            context["address"] = address
    return Poster(
        created_at=func.clock_timestamp(),
        updated_at=func.clock_timestamp(),
        user_id=user,
        business_name=business.name,
        branch_name=branch.name if branch else None,
        selected_contacts=contacts,
        content=content.model_dump() | {"_generation": context},
        **data.model_dump(
            exclude={
                "include_company_info",
                "include_business_name",
                "include_description",
                "include_address",
                "include_branch_name",
                "selected_contact_ids",
                "include_business_email",
                "include_branch_email",
                "include_website",
            }
        ),
    )


def persist(db: Session, item: Poster) -> Draft:
    db.add(item)
    db.flush()
    result = Draft.model_validate(item)
    db.commit()
    return result


@router.post("", status_code=201)
def create(data: Create, db: DB, user: Owner) -> Draft:
    return persist(db, prepare(db, user, data))


@router.post("/with-reference", status_code=201)
def with_reference(
    request: Request,
    db: DB,
    user: Owner,
    store: Store,
    payload: Annotated[str, Form()],
    file: UploadFile,
) -> Draft:
    try:
        data = Create.model_validate_json(payload)
    except ValidationError:
        raise Problem(
            422, "invalid_input", "Check the draft details and dimensions."
        ) from None
    if data.reference_asset_id:
        raise invalid()
    item = prepare(db, user, data)
    raw = sanitized(file, request.app.state.settings.asset_max_bytes)
    with store.change([], raw) as key:
        asset = Asset(
            business_id=item.business_id,
            kind="reference",
            size=len(raw),
            storage_key=key,
        )
        db.add(asset)
        db.flush()
        item.reference_asset_id = asset.id
        return persist(db, item)


@router.get("", response_model=list[Summary])
def recent(
    db: DB,
    user: Owner,
    business_id: int | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    stmt = select(Poster).where(Poster.user_id == user)
    if business_id is not None:
        owned(business_id, user, db)
        stmt = stmt.filter_by(business_id=business_id)
    return db.scalars(
        stmt.order_by(Poster.updated_at.desc(), Poster.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()


@router.get("/overview")
def overview(db: DB, user: Owner, offset: Annotated[int, Query(ge=0)] = 0):
    ready = Render.status == "ready"
    outcome = func.coalesce(Render.status, Workflow.status)
    failed = outcome == "failed"
    total, success, failures = db.execute(
        select(
            func.count(),
            func.count().filter(ready),
            func.count().filter(failed & ready.is_not(True)),
        )
        .select_from(Poster)
        .join(Workflow, Workflow.poster_id == Poster.id)
        .outerjoin(Render, Render.poster_id == Poster.id)
        .where(Poster.user_id == user)
    ).one()
    gallery = db.execute(
        select(Poster, outcome)
        .join(Workflow, Workflow.poster_id == Poster.id)
        .outerjoin(Render, Render.poster_id == Poster.id)
        .where(Poster.user_id == user)
        .order_by(
            func.coalesce(Render.started_at, Workflow.updated_at).desc(),
            Poster.id.desc(),
        )
        .offset(offset)
        .limit(12)
    )
    return {
        "total": total,
        "success": success,
        "failed": failures,
        "businesses": db.scalar(
            select(func.count()).select_from(Business).filter_by(user_id=user)
        ),
        "gallery": [
            Summary.model_validate(item).model_dump()
            | {"outcome": status, "description": item.user_instructions[:100]}
            for item, status in gallery
        ],
    }


def project(poster_id: int, user: Owner, db: DB, request: Request) -> Poster:
    item = db.scalar(select(Poster).filter_by(id=poster_id, user_id=user))
    if not item:
        raise Problem(404, "missing_project", "This draft is unavailable.")
    if request.method != "GET":
        version = request.headers.get("if-match")
        if not version:
            raise Problem(
                428, "version_required", "Refresh the draft before saving changes."
            )
        if version.strip('"') != item.updated_at.isoformat().replace("+00:00", "Z"):
            raise Problem(
                409,
                "stale",
                "This draft changed in another window. Reload before saving.",
            )
    return item


Current = Annotated[Poster, Depends(project)]


@router.get("/{poster_id}", response_model=Draft)
def read(item: Current):
    return item


@router.patch("/{poster_id}")
def edit(data: Edit, db: DB, item: Current, store: Store) -> Draft:
    original = (item.user_instructions, item.voice_transcription)
    if "title" in data.model_fields_set:
        item.title = data.title
    if data.content:
        item.content = item.content | data.content.model_dump(exclude_unset=True)
    if data.user_instructions is not None:
        item.user_instructions = data.user_instructions
    if data.voice_transcription is not None:
        item.voice_transcription = data.voice_transcription
    if not (item.user_instructions or item.voice_transcription):
        raise Problem(422, "empty", "Keep instructions or a voice transcript.")
    if original != (item.user_instructions, item.voice_transcription):
        workflow = db.get(Workflow, item.id)
        if workflow:
            with store.change(render_keys(db, id=item.id)):
                db.delete(workflow)
                return persist(db, item)
    return persist(db, item)


@router.delete("/{poster_id}", status_code=204)
def remove(item: Current, db: DB, store: Store) -> None:
    with store.change(render_keys(db, id=item.id)):
        db.delete(item)
        db.commit()
