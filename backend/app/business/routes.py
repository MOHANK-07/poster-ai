from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.security import DB, authorize, guard
from app.core.errors import Problem
from app.images.models import render_keys

from .models import Asset, Branch, Business, Contact
from .schemas import (
    AssetOut,
    BranchIn,
    BranchOut,
    BranchPatch,
    BusinessIn,
    BusinessPatch,
    ContactIn,
    ContactOut,
    ContactPatch,
    Kind,
    Profile,
    merged,
)
from .storage import Storage, sanitized, storage

router = APIRouter(
    prefix="/api/businesses", tags=["Businesses"], dependencies=[Depends(guard)]
)
Store = Annotated[Storage, Depends(storage)]


def owner(request: Request, db: DB) -> int:
    user, _ = authorize(db, request, "session")
    return user.id


Owner = Annotated[int, Depends(owner)]


def missing() -> Problem:
    return Problem(404, "not_found", "This item could not be found.")


def owned(business_id: int, user: Owner, db: DB) -> Business:
    record = db.scalar(select(Business).filter_by(id=business_id, user_id=user))
    if not record:
        raise missing()
    return record


Current = Annotated[Business, Depends(owned)]


def child[T: (Branch, Contact, Asset)](
    db: Session, business: Business, model: type[T], key: int
) -> T:
    record = db.scalar(select(model).filter_by(business_id=business.id, id=key))
    if not record:
        raise missing()
    return record


def check(request: Request, item: Business | Branch | Contact | Asset) -> None:
    version = request.headers.get("if-match")
    if version and version.strip('"') != item.updated_at.isoformat().replace(
        "+00:00", "Z"
    ):
        raise Problem(409, "stale", "This item changed. Refresh before editing again.")


def save[T](db: Session, item: T) -> T:
    db.add(item)
    db.commit()
    return item


def profiles(
    db: Session, user_id: int, offset: int = 0, limit: int = 50, key: int | None = None
) -> list[Profile]:
    count = (
        select(func.count(Branch.id))
        .where(Branch.business_id == Business.id)
        .scalar_subquery()
    )
    logo = (
        select(Asset.id)
        .where(Asset.business_id == Business.id, Asset.kind == "logo")
        .scalar_subquery()
    )
    query = select(Business, count, logo).where(Business.user_id == user_id)
    if key is not None:
        query = query.where(Business.id == key)
    rows = db.execute(
        query.order_by(Business.is_default.desc(), Business.id)
        .offset(offset)
        .limit(limit)
    )
    return [
        Profile.model_validate(row).model_copy(
            update={"branch_count": total, "logo_id": logo_id}
        )
        for row, total, logo_id in rows
    ]


@router.get("")
def businesses(
    db: DB,
    user: Owner,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Profile]:
    return profiles(db, user, offset, limit)


@router.post("", status_code=201)
def create(data: BusinessIn, db: DB, user: Owner) -> Profile:
    first = db.scalar(select(Business.id).filter_by(user_id=user).limit(1)) is None
    item = Business(**data.model_dump(mode="json"), user_id=user, is_default=first)
    return Profile.model_validate(save(db, item))


@router.get("/{business_id}")
def details(db: DB, b: Current) -> Profile:
    return profiles(db, b.user_id, key=b.id)[0]


@router.patch("/{business_id}")
def edit(request: Request, db: DB, b: Current, data: BusinessPatch) -> Profile:
    check(request, b)
    for field, value in merged(BusinessIn, b, data).model_dump(mode="json").items():
        setattr(b, field, value)
    db.flush()
    result = details(db, b)
    db.commit()
    return result


@router.patch("/{business_id}/default")
def set_default(db: DB, b: Current) -> Profile:
    db.execute(
        update(Business)
        .filter_by(user_id=b.user_id, is_default=True)
        .values(is_default=False)
    )
    b.is_default = True
    db.flush()
    result = details(db, b)
    db.commit()
    return result


@router.delete("/{business_id}", status_code=204)
def delete_business(request: Request, db: DB, b: Current, store: Store) -> None:
    check(request, b)
    keys = db.scalars(select(Asset.storage_key).filter_by(business_id=b.id)).all()
    keys = [*keys, *render_keys(db, business_id=b.id)]
    db.delete(b)
    db.flush()
    if b.is_default:
        replacement = db.scalar(
            select(Business).filter_by(user_id=b.user_id).order_by(Business.id).limit(1)
        )
        if replacement:
            replacement.is_default = True
    with store.change(keys):
        db.commit()


BRANCHES = "/{business_id}/branches"
CONTACTS = "/{business_id}/contacts"
ASSETS = "/{business_id}/assets"


@router.get(BRANCHES, response_model=list[BranchOut])
def branches(db: DB, b: Current):
    return db.scalars(
        select(Branch).filter_by(business_id=b.id).order_by(Branch.id)
    ).all()


def save_branch(
    db: Session, b: Business, data: BranchIn, record: Branch | None = None
) -> Branch:
    if data.is_primary:
        db.execute(
            update(Branch)
            .filter_by(business_id=b.id, is_primary=True)
            .values(is_primary=False)
        )
    item = record or Branch(business_id=b.id)
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    return save(db, item)


@router.post(BRANCHES, response_model=BranchOut, status_code=201)
def add_branch(db: DB, b: Current, data: BranchIn):
    if not db.scalar(select(Branch.id).filter_by(business_id=b.id).limit(1)):
        data.is_primary = True
    return save_branch(db, b, data)


@router.get(BRANCHES + "/{branch_id}", response_model=BranchOut)
def branch(db: DB, b: Current, branch_id: int):
    return child(db, b, Branch, branch_id)


@router.patch(BRANCHES + "/{branch_id}", response_model=BranchOut)
def edit_branch(
    request: Request, db: DB, b: Current, branch_id: int, data: BranchPatch
):
    item = child(db, b, Branch, branch_id)
    check(request, item)
    values = merged(BranchIn, item, data)
    if item.is_primary and not values.is_primary:
        raise Problem(409, "primary", "Select another primary branch first.")
    return save_branch(db, b, values, item)


@router.delete(BRANCHES + "/{branch_id}", status_code=204)
def delete_branch(request: Request, db: DB, b: Current, branch_id: int) -> None:
    item = child(db, b, Branch, branch_id)
    check(request, item)
    db.delete(item)
    db.flush()
    if item.is_primary:
        replacement = db.scalar(
            select(Branch).filter_by(business_id=b.id).order_by(Branch.id).limit(1)
        )
        if replacement:
            replacement.is_primary = True
    db.commit()


@router.get(CONTACTS, response_model=list[ContactOut])
def contacts(db: DB, b: Current):
    return db.scalars(
        select(Contact).filter_by(business_id=b.id).order_by(Contact.id)
    ).all()


def save_contact(
    db: Session, b: Business, data: ContactIn, record: Contact | None = None
) -> Contact:
    if data.branch_id is not None:
        child(db, b, Branch, data.branch_id)
    if data.is_primary:
        db.execute(
            update(Contact)
            .filter_by(
                business_id=b.id,
                branch_id=data.branch_id,
                type=data.type,
                is_primary=True,
            )
            .values(is_primary=False)
        )
    item = record or Contact(business_id=b.id)
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    return save(db, item)


@router.post(CONTACTS, status_code=201, response_model=ContactOut)
def add_contact(db: DB, b: Current, data: ContactIn):
    return save_contact(db, b, data)


@router.get(CONTACTS + "/{contact_id}", response_model=ContactOut)
def contact(db: DB, b: Current, contact_id: int):
    return child(db, b, Contact, contact_id)


@router.patch(CONTACTS + "/{contact_id}", response_model=ContactOut)
def edit_contact(
    request: Request, db: DB, b: Current, contact_id: int, data: ContactPatch
):
    item = child(db, b, Contact, contact_id)
    check(request, item)
    return save_contact(db, b, merged(ContactIn, item, data), item)


@router.delete(CONTACTS + "/{contact_id}", status_code=204)
def delete_contact(request: Request, db: DB, b: Current, contact_id: int) -> None:
    item = child(db, b, Contact, contact_id)
    check(request, item)
    db.delete(item)
    db.commit()


@router.get(ASSETS, response_model=list[AssetOut])
def assets(db: DB, b: Current):
    return db.scalars(
        select(Asset).filter_by(business_id=b.id).order_by(Asset.id)
    ).all()


@router.post(ASSETS, response_model=AssetOut, status_code=201)
def upload(
    request: Request,
    db: DB,
    b: Current,
    store: Store,
    file: UploadFile,
    kind: Annotated[Kind, Form()] = "logo",
):
    raw = sanitized(file, request.app.state.settings.asset_max_bytes)
    old = []
    if kind != "reference":
        previous = db.scalar(select(Asset).filter_by(business_id=b.id, kind=kind))
        if previous:
            old.append(previous.storage_key)
            db.delete(previous)
            db.flush()
    with store.change(old, raw) as key:
        return save(
            db, Asset(business_id=b.id, kind=kind, size=len(raw), storage_key=key)
        )


@router.get(ASSETS + "/{asset_id}", response_class=Response)
def image(db: DB, b: Current, asset_id: int, store: Store) -> Response:
    item = child(db, b, Asset, asset_id)
    return Response(
        store.read(item.storage_key),
        media_type="image/png",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-site",
        },
    )


@router.delete(ASSETS + "/{asset_id}", status_code=204)
def delete_asset(db: DB, b: Current, asset_id: int, store: Store) -> None:
    item = child(db, b, Asset, asset_id)
    with store.change([item.storage_key]):
        db.delete(item)
        db.commit()
