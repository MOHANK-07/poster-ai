"""Exercise Workers AI routing and complete workflows with a mocked HTTP transport."""

import base64
import json
from datetime import UTC, datetime, timedelta
from io import BytesIO

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import select

from app.images import provider
from app.workflow import providers, routes
from tests.legacy_app import settings
from tests.test_business import picture
from tests.test_posters import owned as owned  # noqa: PLC0414
from tests.test_workflow import project

RUN = providers.BASE_URL + "/accounts/" + "a" * 32 + "/ai/run/"


@pytest.fixture()
def api(monkeypatch):
    for key, value in {
        "cerebras_api_key": None,
        "cloudflare_fallback_account_id": None,
        "cloudflare_fallback_api_token": None,
        "cloudflare_image_model": provider.KLEIN_9B,
        "cloudflare_text_model": providers.TEXT_MODEL,
        "cloudflare_vision_model": providers.VISION_MODEL,
        "cloudflare_base_url": providers.BASE_URL,
        "cloudflare_account_id": SecretStr("a" * 32),
        "cloudflare_api_token": SecretStr("fake-workers-key"),
        "cloudflare_workers_free_confirmed": True,
    }.items():
        monkeypatch.setattr(settings, key, value)
    requests = []
    responses = []

    def handle(self, request):
        assert str(request.url) in {
            providers.CEREBRAS_URL,
            RUN + provider.KLEIN_9B,
            RUN + providers.TEXT_MODEL,
            RUN + providers.VISION_MODEL,
        }
        request.read()
        requests.append(request)
        if not responses:
            pytest.fail("unexpected additional request")
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, httpx.Response):
            return result
        return completion(
            [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": result},
                }
            ]
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)

    def call(*replies, image=None):
        responses.extend(replies)
        return providers.complete(
            settings,
            "private prompt",
            {"input": "private detail"},
            image,
            thread_id="offline",
        )

    call.requests = requests
    call.responses = responses
    return call


def completion(choices):
    return httpx.Response(
        200,
        json={
            "success": True,
            "result": {
                "choices": choices,
                "usage": {
                    "prompt_tokens": 30,
                    "completion_tokens": 12,
                    "private": "do not log",
                },
            },
        },
    )


def error(status, message="private-test-value", headers=None, code=None):
    return httpx.Response(
        status,
        json={"success": False, "errors": [{"code": code, "message": message}]},
        headers=headers,
    )


@pytest.mark.parametrize("vision", [False, True])
def test_workers_api_contract(api, vision, caplog):
    target = "Strong visual contrast" if vision else "Render the opening poster"
    assert api(target, image=picture() if vision else None) == target
    (request,) = api.requests
    assert request.headers["authorization"] == "Bearer fake-workers-key"
    assert str(request.url) == RUN + (
        providers.VISION_MODEL if vision else providers.TEXT_MODEL
    )
    body = json.loads(request.content)
    assert body["stream"] is False
    assert "response_format" not in body and "schema" not in str(body)
    if vision:
        assert body["max_completion_tokens"] == 4096 and "max_tokens" not in body
    else:
        assert body["max_tokens"] == 4096 and "max_completion_tokens" not in body
    event = json.loads(caplog.records[-1].message)
    assert event["usage"] == {"prompt_tokens": 30, "completion_tokens": 12}
    assert "do not log" not in caplog.text
    content = body["messages"][1]["content"]
    if vision:
        assert content[0] == {"type": "text", "text": '{"input": "private detail"}'}
        url = content[1]["image_url"]["url"]
        assert url.startswith("data:image/png;base64,")
        assert (
            Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))).format == "PNG"
        )
    else:
        assert json.loads(content) == {"input": "private detail"}
    for secret in (
        "fake-workers-key",
        "private prompt",
        "private detail",
        "data:image",
    ):
        assert secret not in caplog.text


@pytest.mark.parametrize(
    "status,message,code",
    [
        (400, "private-test-value", "request"),
        (400, "invalid schema", "schema"),
        (400, "unsupported parameter", "parameter"),
        (401, "private-test-value", "credentials"),
        (403, "private-test-value", "credentials"),
        (400, "safety policy", "refusal"),
        (404, "model_not_found", "unavailable"),
        (429, "requests per minute", "rate"),
        (429, "private-test-value", "rate"),
        (500, "private-test-value", "provider"),
        (502, "private-test-value", "provider"),
        (503, "private-test-value", "provider"),
        (504, "private-test-value", "deadline"),
    ],
)
def test_http_errors_do_not_retry(api, caplog, status, message, code):
    with pytest.raises(providers.Failure) as caught:
        api(error(status, message))
    assert caught.value.status == status and caught.value.code == code
    assert len(api.requests) == 1
    assert "private-test-value" not in caplog.text


@pytest.mark.parametrize(
    "reply,code",
    [
        (httpx.ReadTimeout("private-test-value"), "timeout"),
        (httpx.ConnectError("private-test-value"), "network"),
        (httpx.Response(200, content=b"not JSON"), "response"),
        (completion([]), "response"),
        (
            completion([{"finish_reason": "stop", "message": {"content": "{"}}]),
            "response",
        ),
        (
            completion(
                [{"finish_reason": "content_filter", "message": {"content": ""}}]
            ),
            "refusal",
        ),
        ({"invalid": 1}, "response"),
        ("   ", "response"),
        ("<think>hidden</think> text", "response"),
        ("fake-workers-key", "response"),
        ('{"not":"plain text"}', "response"),
    ],
)
def test_transport_and_response_failures(api, caplog, reply, code):
    with pytest.raises(providers.Failure, match=code):
        api(reply)
    assert len(api.requests) == 1
    assert "private-test-value" not in caplog.text


@pytest.mark.parametrize("status", [400, 413, 415, 422])
def test_vision_request_rejection(api, status):
    with pytest.raises(providers.Failure, match="vision_request"):
        api(error(status), image=picture())
    assert len(api.requests) == 1


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("cloudflare_workers_free_confirmed", False, "plan"),
        ("cloudflare_api_token", None, "configuration"),
        ("cloudflare_text_model", "unknown", "configuration"),
        ("cloudflare_text_model", "", "configuration"),
        ("cloudflare_account_id", SecretStr("invalid"), "configuration"),
        ("cloudflare_base_url", "https://example.invalid", "configuration"),
    ],
)
def test_configuration_gate(api, monkeypatch, field, value, code):
    monkeypatch.setattr(settings, field, value)
    with pytest.raises(providers.Failure, match=code):
        api()
    assert not api.requests


def test_invalid_reference_never_calls_provider(api):
    with pytest.raises(providers.Failure, match="reference"):
        api(image=b"not an image")
    assert not api.requests


def png():
    return httpx.Response(
        200,
        json={
            "success": True,
            "result": {"image": base64.b64encode(picture()).decode()},
        },
    )


@pytest.mark.parametrize("reference", [True, False])
def test_workflow_uses_workers_ai_for_every_stage(owned, api, reference, caplog):
    c = project(owned, reference)
    if reference:
        api.responses.append("private visual notes")
    api.responses.extend(["private creative prompt", png()])
    c.action()
    assert c.state()["status"] == "ready"
    expected = ([providers.VISION_MODEL] if reference else []) + [
        providers.TEXT_MODEL,
        provider.KLEIN_9B,
    ]
    assert [str(r.url) for r in api.requests] == [RUN + model for model in expected]
    assert ("private visual notes" in api.requests[-2].content.decode()) == reference
    assert b"private creative prompt" in api.requests[-1].content
    assert (b"input_image_0" in api.requests[-1].content) == reference
    for value in [
        "private visual notes",
        "private creative prompt",
        "fake-workers-key",
        "Announce opening",
    ]:
        assert value not in caplog.text + str(c.state())


@pytest.mark.parametrize("status", [429, 503])
def test_retry_after_blocks_duplicate_and_preserves_draft(
    owned, api, monkeypatch, status
):
    c = project(owned)
    original = c.get(c.path).json()
    api.responses.append(error(status, "requests per minute", {"Retry-After": "120"}))
    c.action()
    blocked = c.state()
    assert blocked["status"] == "failed" and not blocked["retryable"]
    deadline = datetime.fromisoformat(blocked["retry_at"])
    assert c.action(revision=1).json() == blocked
    assert len(api.requests) == 1 and c.get(c.path).json() == original
    monkeypatch.setattr(routes, "now", lambda: deadline + timedelta(seconds=1))
    assert c.state()["retryable"] and c.state()["retry_at"] is None
    api.responses.extend(["Celebrate our opening", png()])
    assert c.action(revision=1).status_code == 202
    assert c.state()["status"] == "ready"


def test_retry_after_formats():
    current = datetime(2026, 12, 21, 8, tzinfo=UTC)
    assert providers.retry_deadline("120", current) == current + timedelta(minutes=2)
    assert providers.retry_deadline(
        "Mon, 21 Dec 2026 08:02:00 GMT", current
    ) == current + timedelta(minutes=2)
    assert providers.retry_deadline("garbage", current) is None


def test_legacy_failure_remains_readable():
    from app.workflow.models import Workflow

    row = Workflow(
        status="failed",
        revision=1,
        failure="fallback:deadline:validation",
        updated_at=routes.now(),
    )
    state = routes.view(row)
    assert state.error_code == "validation" and state.retryable
    assert "Gemini" in state.error and "Groq" in state.error


def test_cloudflare_daily_quota_holds_until_utc_reset(owned, api):
    c = project(owned)
    api.responses.append(error(429, code=3036, headers={"Retry-After": "1"}))
    c.action()
    result = c.state()
    assert result["error_code"] == "cloudflare_quota"
    assert not result["retryable"]
    reset = datetime.fromisoformat(result["retry_at"])
    assert reset.tzinfo == UTC
    assert (reset.hour, reset.minute, reset.second) == (0, 0, 0)
    assert c.action(revision=1).json()["error_code"] == "cloudflare_quota"
    assert len(api.requests) == 1


def test_capacity_code_and_documented_response_shape(api):
    with pytest.raises(providers.Failure, match="rate") as caught:
        api(error(429, code=3040))
    assert caught.value.provider_code == "3040"
    assert (
        api(
            httpx.Response(
                200,
                json={"success": True, "result": {"response": "A plain description"}},
            )
        )
        == "A plain description"
    )
    assert len(api.requests) == 2


def test_vision_requires_its_own_model_opt_in(api, monkeypatch):
    monkeypatch.setattr(settings, "cloudflare_vision_model", "")
    with pytest.raises(providers.Failure, match="configuration"):
        api(image=picture())
    assert not api.requests


@pytest.fixture()
def trial(api, monkeypatch):
    monkeypatch.setattr(settings, "cerebras_api_key", SecretStr("fake-trial-key"))
    return api


def cerebras(content="Plain direction"):
    return httpx.Response(
        200,
        json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]},
    )


@pytest.mark.parametrize("vision", [False, True])
@pytest.mark.parametrize(
    "reply",
    [
        error(429),
        error(500),
        error(502),
        error(503),
        error(504),
        error(408),
        httpx.ConnectError("private-test-value"),
        httpx.ReadTimeout("private-test-value"),
        completion([]),
        "  ",
        httpx.Response(200, content=b"invalid"),
    ],
)
def test_trial_fallback(trial, vision, reply, caplog):
    assert (
        trial(reply, cerebras(), image=picture() if vision else None)
        == "Plain direction"
    )
    first, second = trial.requests
    assert str(second.url) == providers.CEREBRAS_URL
    assert second.headers["authorization"] == "Bearer fake-trial-key"
    body = json.loads(second.content)
    assert body["messages"] == json.loads(first.content)["messages"]
    assert body["model"] == ("qwen-3.8-27b" if vision else "gpt-oss-120b")
    assert body["max_completion_tokens"] <= 2048 and "max_tokens" not in body
    assert second.content.count(b"data:image/png;base64,") == int(vision)
    primary, backup = [json.loads(r.message) for r in caplog.records[-2:]]
    assert primary["fallback_attempted"] and primary["fallback_model"] == body["model"]
    assert backup["fallback_result"] == "success"
    assert backup["stage"] == ("vision" if vision else "prompt")
    for secret in ("private", "fake-trial-key", "data:image", "Plain direction"):
        assert secret not in caplog.text


@pytest.mark.parametrize(
    "reply,code",
    [
        (error(401), "credentials"),
        (error(403), "credentials"),
        (error(400), "request"),
        (error(422), "request"),
        (error(400, "safety"), "refusal"),
        (error(404), "unavailable"),
        (RuntimeError("private-test-value"), "workflow"),
        (ValueError("private-test-value"), "workflow"),
    ],
)
def test_trial_not_recoverable(trial, reply, code, caplog):
    with pytest.raises(providers.Failure, match=code):
        trial(reply)
    assert len(trial.requests) == 1
    assert "private-test-value" not in caplog.text


@pytest.mark.parametrize(
    "reply,code",
    [
        (error(401), "credentials"),
        (error(429), "rate"),
        (error(503), "provider"),
        (cerebras(" "), "response"),
        (cerebras("fake-trial-key"), "response"),
        (httpx.ReadTimeout("private"), "timeout"),
    ],
)
def test_both_failures(trial, reply, code, caplog):
    original = httpx.ConnectError("private")
    with pytest.raises(providers.Failure) as caught:
        trial(original, reply)
    failure = caught.value
    assert failure.service == "cerebras" and failure.code == code
    assert (
        failure.primary.service == "cloudflare"
        and failure.primary.__cause__ is original
    )
    assert len(trial.requests) == 2
    assert json.loads(caplog.records[-1].message)["fallback_result"] == "failed"
    assert "private" not in caplog.text and "fake-trial-key" not in caplog.text


def test_trial_workflow(owned, trial):
    c = project(owned, True)
    trial.responses.extend(
        [
            error(503),
            cerebras("Blue diagonal style"),
            error(429),
            cerebras("Final direction"),
            png(),
        ]
    )
    c.action()
    assert c.state()["status"] == "ready"
    assert [str(r.url) for r in trial.requests] == [
        RUN + providers.VISION_MODEL,
        providers.CEREBRAS_URL,
        RUN + providers.TEXT_MODEL,
        providers.CEREBRAS_URL,
        RUN + provider.KLEIN_9B,
    ]
    assert b"Blue diagonal style" in trial.requests[3].content
    assert b"Final direction" in trial.requests[4].content


def test_double_failure_persisted(owned, trial):
    from app.workflow.models import Workflow

    c = project(owned)
    trial.responses.extend([error(429, headers={"Retry-After": "120"}), error(503)])
    c.action()
    state = c.state()
    assert state["stage"] == "prompt" and state["error_code"] == "provider"
    assert not state["retryable"] and state["retry_at"]
    assert "private-test-value" not in str(state)
    assert c.db.scalar(
        select(Workflow.failure).where(Workflow.poster_id == int(c.path.split("/")[-1]))
    ).startswith("prompt/cerebras:rate:provider|")
    assert len(trial.requests) == 2


def test_image_never_uses_cerebras(owned, trial, caplog):
    c = project(owned)
    trial.responses.extend(["Success", error(503)])
    c.action()
    assert c.state()["stage"] == "image"
    assert [str(r.url) for r in trial.requests] == [
        RUN + providers.TEXT_MODEL,
        RUN + provider.KLEIN_9B,
    ]
    assert provider.KLEIN_9B in caplog.text
