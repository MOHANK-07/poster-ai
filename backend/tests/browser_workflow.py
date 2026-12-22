"""Loopback-only browser fixture with both provider boundaries replaced."""

from io import BytesIO

import uvicorn
from PIL import Image

from app import main
from app.core.config import GenerationSettings
from app.images import provider
from app.workflow import providers


def artwork(self, prompt, size, reference=None):
    data = BytesIO()
    Image.new("RGB", (256, 256), "purple").save(data, "PNG")
    return data.getvalue()


if __name__ == "__main__":
    main.settings = GenerationSettings(
        _env_file=None,
        frontend_url=main.origin,
        cloudflare_account_id="a" * 32,
        cloudflare_api_token="offline",
        cloudflare_base_url=provider.BASE_URL,
        cloudflare_image_model=provider.KLEIN_9B,
        cloudflare_text_model=providers.TEXT_MODEL,
        cloudflare_vision_model=providers.VISION_MODEL,
        cloudflare_workers_free_confirmed=True,
    )
    providers.complete = lambda *args, **kwargs: "Purple poster"
    provider.Cloudflare.generate = artwork
    uvicorn.run(main.app, host="127.0.0.1", port=8015, access_log=False)
