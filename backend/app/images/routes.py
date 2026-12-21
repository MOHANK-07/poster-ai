from fastapi import APIRouter, Depends, Response

from app.auth.security import DB, guard
from app.business.routes import Store
from app.core.errors import Problem
from app.posters.routes import Current

from .models import Render

router = APIRouter(
    prefix="/api/posters/{poster_id}",
    tags=["Poster artwork"],
    dependencies=[Depends(guard)],
)


@router.get("/image")
def image(item: Current, db: DB, store: Store, download: bool = False) -> Response:
    row = db.get(Render, item.id)
    if not row or row.status != "ready":
        raise Problem(404, "missing_image", "The poster image is not ready.")
    return Response(
        store.read(row.storage_key),
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="poster-{item.id}.png"'
            if download
            else "inline",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
