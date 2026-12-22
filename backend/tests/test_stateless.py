import base64
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.core.config import GenerationSettings
from app.images import provider
from app.workflow import prompts, providers

payload = {"instructions": "Coffee", "format": "custom", "width": 240, "height": 240}


def image(color):
    data = BytesIO()
    Image.new("RGB", (32, 32), color).save(data, "PNG")
    return data.getvalue()


def url(color):
    return "data:image/png;base64," + base64.b64encode(image(color)).decode()


@pytest.fixture()
def web(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    config = GenerationSettings(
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
    monkeypatch.setattr(main, "settings", config)
    main.starts.clear()
    calls = []

    def complete(settings, task, data, *, image=None, thread_id):
        calls.append((task, data, image))
        return "blue sky"

    def generate(self, prompt, size, reference=None):
        calls.append(("image", prompt, reference))
        return image("blue")

    monkeypatch.setattr(providers, "complete", complete)
    monkeypatch.setattr(provider.Cloudflare, "generate", generate)
    with TestClient(
        main.app, headers={"Origin": main.origin, "X-PosterAI": "1"}
    ) as client:
        client.calls = calls
        yield client
    main.starts.clear()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("reference", [True, False])
def test_generation(web, reference):
    data = {**payload, "business": {"name": "Cafe", "logo": url("red"), "phone": "123"}}
    if reference:
        data["reference"] = url("green")
    result = web.post("/api/generate", json=data)
    assert result.status_code == 200
    assert result.headers["content-type"] == "image/png"
    assert "no-store" in result.headers["cache-control"]
    assert "set-cookie" not in result.headers
    with Image.open(BytesIO(result.content)) as png:
        assert png.format == "PNG" and png.size == (240, 240)
        assert png.getpixel((30, 30)) == (255, 0, 0)
    assert [call[0] for call in web.calls] == (
        [prompts.VISION] if reference else []
    ) + [prompts.ENGINEER, "image"]
    brief = web.calls[-2][1]["brief"]
    assert brief["brand_name"] == "Cafe" and brief["contacts"] == ["Phone: 123"]
    assert "logo" not in brief
    assert bool(web.calls[-1][2]) == reference
    assert web.post("/api/generate", json=payload).status_code == 200
    assert "brand_name" not in web.calls[-2][1]["brief"]
    assert web.calls[-1][2] is None


def test_public_surface(web):
    assert web.get("/api/health").json() == {
        "status": "ok",
        "generation_configured": True,
        "vision_configured": True,
    }
    assert {r.path for r in main.app.routes} == {"/api/generate", "/api/health"}
    assert not hasattr(main.app.state, "engine")
    for path in [
        "auth/me",
        "posters",
        "businesses",
        "posters/1/image",
        "posters/overview",
    ]:
        assert web.get("/api/" + path).status_code == 404
    assert web.post("/api/posters/with-reference").status_code == 404


@pytest.mark.parametrize(
    "extra",
    [
        {"reference": "oops"},
        {"reference": url("red").replace("png", "jpeg")},
        {"business": {"name": " "}},
        {"instructions": " "},
        {"width": 7000},
        {"business_id": 1},
    ],
)
def test_invalid(web, extra):
    assert web.post("/api/generate", json={**payload, **extra}).status_code == 422
    assert not web.calls


def test_origin_rate_and_size(web):
    for header in [{"Origin": "https://outside.example"}, {"X-PosterAI": "0"}]:
        assert (
            web.post("/api/generate", json=payload, headers=header).status_code == 403
        )
    assert (
        web.post(
            "/api/generate", json=payload, headers={"Content-Length": "99999999"}
        ).status_code
        == 413
    )
    for _ in range(6):
        assert web.post("/api/generate", json={}).status_code == 422
    assert web.post("/api/generate", json=payload).status_code == 429
    assert not web.calls


def test_provider_error(web, monkeypatch, caplog):
    def failure(*args, **kwargs):
        raise provider.Failure("quota", status=429, detail="private")

    monkeypatch.setattr(provider.Cloudflare, "generate", failure)
    result = web.post("/api/generate", json={**payload, "reference": url("green")})
    assert result.status_code == 429 and result.json()["error"]["code"] == "quota"
    for text in ["Coffee", "private", "base64", "offline"]:
        assert text not in caplog.text + result.text


def test_plan_guard(web, monkeypatch):
    monkeypatch.setattr(main.settings, "cloudflare_workers_free_confirmed", False)
    assert web.post("/api/generate", json=payload).status_code == 503
    assert not web.calls


def test_config(web, monkeypatch):
    monkeypatch.setattr(main.settings, "cloudflare_api_token", None)
    assert not web.get("/api/health").json()["generation_configured"]
    assert web.post("/api/generate", json=payload).status_code == 503
    assert not web.calls


def test_concurrent_request_rejected(web, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    entered, finish = Event(), Event()

    def render(*args):
        entered.set()
        assert finish.wait(5)
        return image("blue")

    monkeypatch.setattr(provider.Cloudflare, "generate", render)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(web.post, "/api/generate", json=payload)
        try:
            assert entered.wait(5)
            assert (
                web.post(
                    "/api/generate", json={**payload, "instructions": "Tea"}
                ).status_code
                == 429
            )
        finally:
            finish.set()
        assert first.result().status_code == 200
    assert len(web.calls) == 1
