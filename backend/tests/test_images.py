import base64
import json
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr

from app.core.config import Settings
from app.images import provider
from app.images.composition import compose, prepare_reference
from tests.legacy_app import settings
from tests.test_business import picture, signin, upload
from tests.test_posters import add
from tests.test_posters import owned as owned  # noqa: PLC0414
from tests.test_workflow import flow as flow  # noqa: PLC0414
from tests.test_workflow import project

ORIGINAL = provider.Cloudflare.generate


@pytest.fixture()
def art(flow, monkeypatch):
    monkeypatch.setattr(provider.Cloudflare, "generate", ORIGINAL)

    monkeypatch.setattr(settings, "cloudflare_fallback_account_id", None)
    monkeypatch.setattr(settings, "cloudflare_fallback_api_token", None)
    monkeypatch.setattr(settings, "cloudflare_workers_free_confirmed", True)
    monkeypatch.setattr(settings, "cloudflare_account_id", SecretStr("a" * 32))
    monkeypatch.setattr(settings, "cloudflare_api_token", SecretStr("test"))
    monkeypatch.setattr(settings, "cloudflare_image_model", provider.MODEL)
    monkeypatch.setattr(settings, "cloudflare_base_url", provider.BASE_URL)
    flow.sent = []
    flow.result = picture()

    def respond(self, request):
        assert request.method == "POST"
        assert (
            request.url.path
            == "/client/v4/accounts/" + ("a" * 32) + "/ai/run/" + provider.MODEL
        )
        assert request.headers["authorization"] == "Bearer test"
        assert request.headers["content-type"].startswith(
            "multipart/form-data; boundary="
        )
        flow.sent.append(request.read())
        if isinstance(flow.result, Exception):
            raise flow.result
        if isinstance(flow.result, httpx.Response):
            return flow.result
        if isinstance(flow.result, int):
            return httpx.Response(flow.result)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {"image": base64.b64encode(flow.result).decode()},
            },
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    return flow


def test_gate(art, monkeypatch):
    c = project(art)
    assert c.action(revision=1).status_code == 409
    assert c.action(content={"headline": "fake"}).status_code == 422
    assert (
        c.post(
            c.path + "/generate-image",
            headers={"Origin": "https://other.invalid"},
            json={"revision": 0},
        ).status_code
        == 403
    )
    monkeypatch.setattr(settings, "cloudflare_workers_free_confirmed", False)
    assert c.action().status_code == 503
    assert not c.sent and not c.calls


def test_render(art, monkeypatch):
    c = art
    b = c.path
    branch = add(c, b + "/branches", name="West", email="west@example.com")
    add(c, b + "/branches", name="East", email="east@example.com")
    upload(c, b)
    c.payload.update(branch_id=branch, include_branch_email=True, include_logo=True)
    project(c, True)
    rev = 0
    assert c.action("generate-image", rev).status_code == 202
    status = c.get(c.path + "/image-status").json()
    assert status["status"] == "ready", status
    assert c.action("generate-image", rev).json() == status and len(c.sent) == 1
    assert b"Create a balanced Print poster" in c.sent[0]
    assert b'name="input_image_0"' in c.sent[0]
    assert "west@example.com" in str(c.calls) and "east@example.com" not in str(c.calls)
    response = c.get(c.path + "/image?download=true")
    poster_id = c.path.split("/")[-1]
    assert response.headers["content-type"] == "image/png"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="poster-{poster_id}.png"'
    )
    preview = c.get(c.path + "/image")
    assert preview.headers["content-disposition"] == "inline"
    assert preview.content == response.content
    assert "no-store" in response.headers["cache-control"]
    image = Image.open(BytesIO(response.content))
    assert image.format == "PNG" and image.size == (1080, 1080)
    assert image.getpixel((120, 120)) == (0, 128, 0)
    assert any(
        f.read_bytes() == response.content for f in settings.asset_root.glob("*.png")
    )
    assert c.delete(b).is_success
    assert not list(settings.asset_root.glob("*.png"))


@pytest.mark.parametrize(
    "result,error",
    [
        (httpx.ReadTimeout("private"), "timeout"),
        (503, "provider"),
        (b"invalid", "invalid"),
        (picture("GIF"), "invalid"),
    ],
)
def test_failure_and_retry(art, result, error):
    c = project(art)
    rev = 0
    c.result = result
    c.action("generate-image", rev)
    assert provider.MESSAGES[error] in c.get(c.path + "/image-status").json()["error"]
    assert c.get(c.path + "/image").status_code == 404
    c.result = picture()
    c.action(revision=1)
    assert c.get(c.path + "/image").is_success
    assert c.patch(
        c.path, json={"user_instructions": "Changed"}, headers=c.version
    ).is_success
    assert not list(settings.asset_root.glob("*.png"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("cloudflare_account_id", None),
        ("cloudflare_api_token", None),
        ("cloudflare_image_model", "@cf/black-forest-labs/flux-2-dev"),
        ("cloudflare_base_url", "https://example.invalid"),
    ],
)
def test_configuration_guard(art, monkeypatch, field, value):
    monkeypatch.setattr(settings, field, value)
    c = project(art)
    assert c.action("generate-image", 0).status_code == 503
    assert not c.sent


def test_root_config(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    assert Settings.model_config["env_file"] == root / ".env"
    monkeypatch.chdir(tmp_path)
    for key in (
        "ACCOUNT_ID",
        "API_TOKEN",
        "FALLBACK_ACCOUNT_ID",
        "FALLBACK_API_TOKEN",
        "BASE_URL",
        "IMAGE_MODEL",
    ):
        monkeypatch.delenv("CLOUDFLARE_" + key, raising=False)
    from dotenv import dotenv_values

    values = dotenv_values(root / ".env")
    config = Settings()
    for key in (
        "cloudflare_account_id",
        "cloudflare_api_token",
        "cloudflare_fallback_account_id",
        "cloudflare_fallback_api_token",
        "cloudflare_base_url",
        "cloudflare_image_model",
    ):
        value = getattr(config, key)
        matches = (
            value.get_secret_value() if isinstance(value, SecretStr) else value
        ) == (values.get(key.upper()) or Settings.model_fields[key].default)
        assert matches


@pytest.mark.parametrize(
    "reply,code",
    [
        (httpx.Response(429, json={"errors": [{"code": 3036}]}), "quota"),
        (httpx.Response(429), "limited"),
        (httpx.Response(403), "credentials"),
        (httpx.Response(200, json={"result": {"image": "?"}}), "invalid"),
        (httpx.Response(200, json={"success": False}), "provider"),
    ],
)
def test_cloudflare_errors(art, reply, code):
    c = project(art)
    c.result = reply
    c.action("generate-image", 0)
    assert provider.MESSAGES[code] in c.get(c.path + "/image-status").json()["error"]
    assert c.state()["status"] == "failed" and len(c.sent) == 1
    assert b"input_image_0" not in c.sent[0]


@pytest.mark.parametrize(
    "size",
    [(1080, 1350), (1080, 1080), (1080, 1920), (2480, 3508), (128, 6000), (6000, 128)],
)
def test_inference_size(size):
    w, h = provider.artwork_size(size)
    assert 256 <= w <= 1920 and 256 <= h <= 1920
    assert w % 16 == h % 16 == 0
    assert Image.open(BytesIO(compose(picture(), size, None))).size == size


def test_reference():
    data = BytesIO()
    Image.new("RGB", (1100, 550)).save(data, "PNG")
    assert Image.open(BytesIO(prepare_reference(data.getvalue()))).size == (496, 248)
    with pytest.raises(provider.Failure, match="invalid"):
        prepare_reference(b"corrupt")


def test_private(art):
    c = project(art)
    rev = 0
    c.action("generate-image", rev)
    signin(c)
    for code in (404, 401):
        assert c.get(c.path + "/image").status_code == code
        assert c.get(c.path + "/image?download=true").status_code == code
        assert c.get(c.path + "/image-status").status_code == code
        assert c.action("generate-image", rev).status_code == code
        c.cookies.clear()


def test_delete_draft_removes_png(art):
    c = project(art)
    c.action("generate-image", 0)
    assert c.get(c.path + "/image").is_success
    assert c.delete(c.path, headers=c.version).is_success
    assert not list(settings.asset_root.glob("*.png"))


def test_a4_export():
    size = (2480, 3508)
    png = compose(picture(), size, None)
    im = Image.open(BytesIO(png))
    assert im.size == size and round(im.info["dpi"][0]) == 300


def test_size_limit():
    with pytest.raises(provider.Failure, match="invalid"):
        provider.receive(httpx.Response(200, content=b"x" * 18_000_001), float("inf"))


@pytest.mark.parametrize(
    ("result", "code", "status"),
    [
        (httpx.ConnectError("private-test-value"), "network", None),
        (httpx.Response(404), "model", 404),
        (httpx.Response(408), "timeout", 408),
        (
            httpx.Response(
                429, json={"errors": [{"code": 3036, "message": "private-test-value"}]}
            ),
            "quota",
            429,
        ),
        (httpx.Response(403), "credentials", 403),
        (b"private-test-value", "invalid", 200),
    ],
)
def test_art_error_contract(art, result, code, status, caplog):
    c = project(art)
    rev = 0
    saved = c.get(c.path).json()
    c.result = result
    assert c.action("generate-image", rev).status_code == 202
    response = c.get(c.path + "/image-status")
    assert response.status_code == 200 and response.json()["error_code"] == code
    assert c.get(c.path).json() == saved and len(c.sent) == 1
    event = json.loads(
        next(r.message for r in caplog.records if r.name == "posterai.generation")
    )
    assert event["service"] == "cloudflare" and event["category"] == code
    assert event["http_status"] == status and event["workflow_id"]
    assert "private-test-value" not in response.text + caplog.text


@pytest.mark.parametrize("code", ["render", "storage", "database"])
def test_local_failure(art, code, monkeypatch, caplog):
    from unittest.mock import Mock

    from sqlalchemy.exc import OperationalError

    from app.business.storage import LocalStorage
    from app.core.errors import Problem
    from app.images import composition

    c = project(art)
    rev = 0
    saved = c.get(c.path).json()
    if code == "render":
        monkeypatch.setattr(
            composition, "compose", Mock(side_effect=OSError("private-test-value"))
        )
    else:
        fault = (
            Problem(503, "storage", "private-test-value")
            if code == "storage"
            else OperationalError("private-test-value", {}, Exception())
        )
        monkeypatch.setattr(LocalStorage, "change", Mock(side_effect=fault))
    c.action("generate-image", rev)
    state = c.get(c.path + "/image-status").json()
    assert state["error_code"] == code and state["status"] == "failed"
    assert "private-test-value" not in caplog.text + str(state)
    assert c.get(c.path).json() == saved


def test_quota_does_not_resubmit_until_reset(art, monkeypatch):
    from datetime import timedelta

    from app.workflow import routes

    c = project(art)
    c.result = httpx.Response(429, json={"errors": [{"code": 3036}]})
    rev = 0
    c.action("generate-image", rev)
    assert not c.get(c.path + "/image-status").json()["retryable"]
    assert c.action(revision=1).json()["error_code"] == "quota"
    assert len(c.sent) == 1
    tomorrow = routes.now() + timedelta(days=1)
    monkeypatch.setattr(routes, "now", lambda: tomorrow)
    assert c.get(c.path + "/image-status").json()["retryable"]


def test_klein_9b_uses_the_exact_endpoint(monkeypatch):
    config = Settings(
        cloudflare_workers_free_confirmed=True,
        cloudflare_account_id=SecretStr("a" * 32),
        cloudflare_api_token=SecretStr("test"),
        cloudflare_base_url=provider.BASE_URL,
        cloudflare_image_model=provider.KLEIN_9B,
    )
    png = picture()
    calls = []

    def respond(self, request):
        calls.append(request.url.path)
        assert request.method == "POST"
        body = request.read()
        assert b'name="width"\r\n\r\n1024' in body
        assert b'name="height"\r\n\r\n1024' in body
        return httpx.Response(
            200,
            json={"success": True, "result": {"image": base64.b64encode(png).decode()}},
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    assert provider.Cloudflare(config).generate("synthetic prompt", (1080, 1080)) == png
    assert calls == [f"/client/v4/accounts/{'a' * 32}/ai/run/{provider.KLEIN_9B}"]


def test_image_retry_after_blocks_new_work(art):
    c = project(art)
    c.result = httpx.Response(429, headers={"Retry-After": "300"})
    c.action()
    state = c.state()
    assert state["retry_at"] and not state["retryable"]
    assert c.action(revision=1).json() == state
    assert len(c.sent) == 1 and len(c.calls) == 1


@pytest.fixture()
def accounts(monkeypatch):
    for key, value in {
        "cloudflare_workers_free_confirmed": True,
        "cloudflare_base_url": provider.BASE_URL,
        "cloudflare_image_model": provider.KLEIN_9B,
        "cloudflare_account_id": SecretStr("a" * 32),
        "cloudflare_fallback_account_id": SecretStr("b" * 32),
        "cloudflare_api_token": SecretStr("primary-secret"),
        "cloudflare_fallback_api_token": SecretStr("secondary-secret"),
    }.items():
        monkeypatch.setattr(settings, key, value)
    requests = []
    replies = []

    def respond(self, request):
        request.read()
        requests.append(request)
        assert len(requests) <= 2 and replies, "Unexpected image request"
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx.Response(reply)
        return reply

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    return requests, replies


def artwork():
    return httpx.Response(
        200, json={"result": {"image": base64.b64encode(picture()).decode()}}
    )


def draw():
    return provider.Cloudflare(settings, thread_id="offline").generate(
        "private idea", (1080, 1350), b"private reference"
    )


def test_primary_success_only(accounts, caplog):
    requests, replies = accounts
    replies.append(artwork())
    assert draw() == picture()
    assert len(requests) == 1
    event = json.loads(caplog.records[-1].message)
    assert event["account_role"] == "primary" and not event["fallback_attempted"]


@pytest.mark.parametrize(
    "failure",
    [
        429,
        408,
        500,
        502,
        503,
        504,
        httpx.Response(
            503, json={"errors": [{"message": "upstream connection refused"}]}
        ),
        httpx.ReadTimeout("private"),
        httpx.ConnectError("private"),
    ],
)
def test_account_fallback_reuses_multipart(accounts, failure, caplog):
    requests, replies = accounts
    replies.extend([failure, artwork()])
    assert draw() == picture()
    first, second = requests
    for request, identifier, token in [
        (first, "a" * 32, "primary-secret"),
        (second, "b" * 32, "secondary-secret"),
    ]:
        assert request.method == "POST"
        assert (
            str(request.url)
            == f"{provider.BASE_URL}/accounts/{identifier}/ai/run/{provider.KLEIN_9B}"
        )
        assert request.headers["authorization"] == "Bearer " + token
        assert identifier not in caplog.text and token not in caplog.text
    assert first.content == second.content
    assert first.headers["content-type"] == second.headers["content-type"]
    assert first.extensions["timeout"] == second.extensions["timeout"]
    assert b"private idea" in first.content and b"private reference" in first.content
    assert "private" not in caplog.text
    events = [
        json.loads(r.message) for r in caplog.records if r.name == "posterai.generation"
    ]
    assert [e["account_role"] for e in events] == ["primary", "fallback"]
    assert all(
        e["workflow_id"] == "offline" and e["fallback_attempted"] for e in events
    )
    assert events[1]["fallback_result"] == "success" and events[1]["http_status"] == 200


@pytest.mark.parametrize(
    "failure,category",
    [
        (400, "request"),
        (401, "credentials"),
        (403, "credentials"),
        (404, "model"),
        (415, "request"),
        (422, "request"),
        (501, "provider"),
        (httpx.Response(429, json={"errors": [{"code": 3036}]}), "quota"),
        (httpx.Response(503, json={"errors": [{"code": 5035}]}), "model"),
        (
            httpx.Response(503, json={"errors": [{"message": "safety refusal"}]}),
            "refusal",
        ),
        (httpx.Response(500, json={"error": "unsupported image payload"}), "request"),
        (httpx.Response(200, json={"result": {"image": "bad"}}), "invalid"),
    ],
)
def test_permanent_image_errors_stop(accounts, failure, category):
    requests, replies = accounts
    replies.append(failure)
    with pytest.raises(provider.Failure, match=category):
        draw()
    assert len(requests) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", None),
        ("api_token", None),
        ("account_id", SecretStr("A" * 32)),
        ("account_id", SecretStr("malformed")),
        ("api_token", SecretStr("bad\nheader")),
    ],
)
def test_incomplete_or_duplicate_fallback(accounts, monkeypatch, field, value):
    monkeypatch.setattr(settings, "cloudflare_fallback_" + field, value)
    requests, replies = accounts
    replies.append(429)
    with pytest.raises(provider.Failure, match="limited"):
        draw()
    assert len(requests) == 1


def test_both_accounts_fail(accounts, caplog):
    requests, replies = accounts
    replies.extend(
        [
            httpx.Response(429, headers={"Retry-After": "120"}),
            httpx.Response(
                503, json={"errors": [{"message": "primary-secret secondary-secret"}]}
            ),
        ]
    )
    with pytest.raises(provider.Failure) as caught:
        draw()
    failure = caught.value
    assert failure.status == 503 and failure.primary.status == 429
    assert failure.__cause__ is failure.primary
    assert failure.retry_at == failure.primary.retry_at and failure.retry_at
    assert json.loads(caplog.records[-1].message)["fallback_result"] == "failed"
    assert len(requests) == 2
    assert "secret" not in caplog.text + str(failure)


@pytest.mark.parametrize("success", [True, False])
def test_account_workflow(art, accounts, success, caplog):
    from sqlalchemy import select

    from app.workflow.models import Workflow

    requests, replies = accounts
    replies.extend(
        [
            503,
            artwork()
            if success
            else httpx.Response(429, headers={"Retry-After": "120"}),
        ]
    )
    c = project(art, True)
    c.action()
    state = c.state()
    assert len(requests) == 2
    assert b"input_image_0" in requests[0].content == requests[1].content
    if success:
        assert state["status"] == "ready"
        data = c.get(c.path + "/image").content
        with Image.open(BytesIO(data)) as image:
            assert image.format == "PNG" and image.size == (1080, 1080)
    else:
        assert state["status"] == "failed" and state["error_code"] == "limited"
        assert not state["retryable"] and state["retry_at"]
        assert c.db.scalar(
            select(Workflow.failure).where(
                Workflow.poster_id == int(c.path.split("/")[-1])
            )
        ).startswith("image/accounts:provider:limited|")
        assert c.get(c.path + "/image").status_code == 404
    for secret in [
        "primary-secret",
        "secondary-secret",
        "a" * 32,
        "b" * 32,
        "Authorization",
    ]:
        assert secret not in caplog.text + str(state)
