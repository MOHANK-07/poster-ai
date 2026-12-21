"""Local browser fixture. Run through frontend/tests/workflow.cjs only."""

import os
import time
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import uvicorn
from alembic import command
from alembic.config import Config
from PIL import Image, ImageDraw, ImageFont
from pydantic import SecretStr
from sqlalchemy.schema import CreateSchema, DropSchema

from app.auth import mail
from app.core.database import build_engine
from app.images import provider
from app.main import app, settings
from app.workflow import providers


def demo_art(portrait: bool) -> bytes:
    """Distinct, labelled test renders make stretching and cropping visible."""
    width, height = 800, 1000 if portrait else 800
    background, ink, accent = (
        ("#20234a", "#fdf0d5", "#a8aeff")
        if portrait
        else ("#ffe5b4", "#431f28", "#ef623b")
    )
    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 126)
    draw.text(
        (400, 65), "ORBIT" if portrait else "SOL", fill=ink, font=font, anchor="mt"
    )
    for index in range(14):
        x = 100 + index * 19
        y = 250 + index * 12
        draw.ellipse((x, y, x + 350, y + height - 562), outline=accent, width=9)
    draw.text(
        (400, height - 60),
        "POSTER STUDIO    /    DEMO ARTWORK",
        anchor="ms",
        fill=ink,
        font=ImageFont.truetype("DejaVuSans.ttf", 24),
    )
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def capture(_settings, _email, _purpose, code):
    os.write(3, (code + "\n").encode())


def generate(_settings, _task, _inputs, image=None, *, thread_id):
    return (
        "Cool colors with a bold headline"
        if image
        else "Create a Studio opening poster."
    )


if __name__ == "__main__":
    schema = "test_browser_" + uuid4().hex
    engine = build_engine(settings)
    settings.smtp_host = None
    mail.deliver = capture
    providers.complete = generate
    assets = TemporaryDirectory()
    settings.asset_root = Path(assets.name)
    settings.cloudflare_api_token = SecretStr("fixture-only")
    settings.cloudflare_account_id = SecretStr("a" * 32)
    settings.cloudflare_workers_free_confirmed = True
    settings.cloudflare_text_model = providers.TEXT_MODEL
    settings.cloudflare_vision_model = providers.VISION_MODEL
    settings.cloudflare_image_model = provider.KLEIN_9B
    settings.cloudflare_base_url = provider.BASE_URL
    outcomes = iter(
        [provider.Failure("limited", status=429), demo_art(False), demo_art(True)]
    )

    def artwork(*_):
        time.sleep(1)
        outcome = next(outcomes)
        if isinstance(outcome, provider.Failure):
            raise outcome
        return outcome

    provider.Cloudflare.generate = artwork
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        os.environ["PGOPTIONS"] = "-c search_path=" + schema
        command.upgrade(Config("alembic.ini"), "head")
        uvicorn.run(app, host="127.0.0.1", port=8015, access_log=False)
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
