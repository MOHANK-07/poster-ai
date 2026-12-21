import logging
import re
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from io import BytesIO
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from fastapi import Request, UploadFile
from PIL import Image, ImageOps

from app.core.errors import Problem


class Storage(Protocol):
    def read(self, key: str) -> bytes: ...
    def change(
        self, remove: Sequence[str], content: bytes | None = None
    ) -> AbstractContextManager[str | None]: ...


def sanitized(upload: UploadFile, limit: int) -> bytes:
    invalid = Problem(
        422,
        "invalid_image",
        "Choose a valid, single-frame PNG, JPEG or WebP image up to 12 megapixels.",
    )
    too_large = Problem(413, "too_large", "This image exceeds the upload limit.")
    if not upload.filename or any(
        s in upload.filename for s in ("/", "\\", "..", "\x00")
    ):
        raise invalid
    raw = upload.file.read(limit + 1)
    if len(raw) > limit:
        raise too_large
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            if (
                image.get_format_mimetype() != upload.content_type
                or image.width * image.height > 12_000_000
                or getattr(image, "is_animated", False)
            ):
                raise invalid
            image.verify()
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            image.load()
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            pixels.info.clear()
            result = BytesIO()
            pixels.save(result, "PNG")
            return result.getvalue()
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        EOFError,
        OverflowError,
    ):
        raise invalid from None


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def path(self, key: str) -> Path:
        file = self.root / key
        if not re.fullmatch(r"[a-f0-9]{32}\.png", key) or file.is_symlink():
            raise Problem(404, "missing_image", "Image unavailable.")
        return file

    def read(self, key: str) -> bytes:
        try:
            return self.path(key).read_bytes()
        except OSError:
            raise Problem(
                503, "storage", "Image unavailable. Try again later."
            ) from None

    @contextmanager
    def change(
        self, remove: Sequence[str], content: bytes | None = None
    ) -> Iterator[str | None]:
        # Stage removals until the caller commits the database transaction.
        pending = []
        created = None
        committed = False
        try:
            try:
                if content is not None:
                    self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
                    target = self.path(uuid4().hex + ".png")
                    with target.open("xb") as output:
                        created = target
                        target.chmod(0o600)
                        output.write(content)
                for key in remove:
                    old = self.path(key)
                    if old.exists():
                        staged = self.root / (".delete-" + key)
                        old.rename(staged)
                        pending.append((old, staged))
                yield created.name if created else None
                committed = True
            finally:
                if not committed:
                    for old, staged in pending:
                        staged.rename(old)
                    if created:
                        created.unlink(missing_ok=True)
        except OSError:
            raise Problem(
                503, "storage", "Could not save your changes. Try again later."
            ) from None
        for _, staged in pending:
            try:
                staged.unlink()
            except OSError:
                logging.getLogger(__name__).warning("Private asset cleanup pending")


def storage(request: Request) -> Storage:
    return LocalStorage(request.app.state.settings.asset_root)
