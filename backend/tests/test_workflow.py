from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy import text

from app.images import provider
from app.workflow import prompts, providers, routes
from tests.legacy_app import settings
from tests.test_business import picture, signin
from tests.test_posters import (
    add,
    post_image,
)
from tests.test_posters import owned as owned  # noqa: PLC0414 - shared pytest fixture


@pytest.fixture()
def flow(owned, monkeypatch):
    for key, value in {
        "cloudflare_text_model": providers.TEXT_MODEL,
        "cloudflare_vision_model": providers.VISION_MODEL,
        "cloudflare_image_model": provider.KLEIN_9B,
        "cloudflare_base_url": providers.BASE_URL,
        "cloudflare_account_id": SecretStr("a" * 32),
        "cloudflare_api_token": SecretStr("offline-token"),
        "cloudflare_workers_free_confirmed": True,
    }.items():
        monkeypatch.setattr(settings, key, value)
    owned.calls = []
    owned.fail = None

    def fake(config, task, inputs, image=None, *, thread_id):
        stage = "vision" if image is not None else "prompt"
        assert routes._active_stages[thread_id] == stage
        assert task == (prompts.VISION if image is not None else prompts.ENGINEER)
        owned.calls.append((stage, inputs, image))
        if stage == owned.fail:
            raise providers.Failure("timeout")
        return (
            "blue geometric layout"
            if image is not None
            else "Create a balanced Print poster"
        )

    def artwork(self, prompt, size, reference=None):
        owned.calls.append(("image", prompt, reference))
        if owned.fail == "image":
            raise provider.Failure("provider", status=503)
        return picture()

    monkeypatch.setattr(providers, "complete", fake)
    monkeypatch.setattr(provider.Cloudflare, "generate", artwork)
    return owned


def project(c, reference=False):
    if reference:
        item = post_image(c, picture()).json()
    else:
        key = add(c, "/api/posters", **c.payload)
        item = c.get(f"/api/posters/{key}").json()
    c.path = "/api/posters/" + str(item["id"])
    c.version = {"If-Match": item["updated_at"]}
    c.state = lambda: c.get(c.path + "/workflow").json()

    def action(route="generate-image", revision=0, content=None):
        body = {"revision": revision}
        if content is not None:
            body["content"] = content
        return c.post(c.path + "/" + route, json=body, headers=c.version)

    c.action = action
    return c


@pytest.mark.parametrize("reference", [True, False])
def test_direct(flow, reference):
    flow.payload.update(
        voice_transcription="Use bold type",
        poster_format="instagram_portrait",
        height=1350,
    )
    c = project(flow, reference)
    original = c.get(c.path).json()
    assert c.action().json()["status"] == "generating"
    result = c.state()
    assert result["status"] == "ready" and result["image_url"] == c.path + "/image"
    assert "content" not in result and "approved_at" not in result
    assert c.get(result["image_url"]).is_success
    assert c.get(c.path).json() == original
    assert c.action().json() == result
    assert c.action(revision=1).json() == result
    assert [x[0] for x in c.calls] == (["vision"] if reference else []) + [
        "prompt",
        "image",
    ]
    _, inputs, image = c.calls[-2]
    assert image is None
    assert inputs["brief"]["transcript"] == "Use bold type"
    assert inputs["brief"]["instructions"] == "Announce opening"
    assert inputs["brief"]["ratio"] == "4:5"
    assert inputs["brief"]["orientation"] == "portrait"
    assert inputs.get("visual_notes") == (
        "blue geometric layout" if reference else None
    )
    assert bool(c.calls[-1][2]) == reference
    assert "Create a balanced Print poster" in c.calls[-1][1]
    assert "1080 × 1350 px" in c.calls[-1][1]
    assert (
        c.db.scalar(
            text(
                "SELECT count(*) FROM checkpoints JOIN poster_workflows USING(thread_id) WHERE poster_id=:id"
            ),
            {"id": original["id"]},
        )
        > 0
    )
    assert not c.db.scalar(
        text(
            "SELECT count(*) FROM checkpoint_writes JOIN poster_workflows USING(thread_id) WHERE poster_id=:id AND channel='__interrupt__'"
        ),
        {"id": original["id"]},
    )
    for route in [
        "approve-content",
        "regenerate-content",
        "generate-content",
        "generated-content",
    ]:
        assert c.action(route).status_code in (404, 405)


@pytest.mark.parametrize("stage", ["vision", "prompt", "image"])
def test_stop_on_failure(flow, stage):
    c = project(flow, True)
    c.fail = stage
    c.action()
    result = c.state()
    assert result["status"] == "failed" and result["retryable"]
    assert result["stage"] == stage and not routes._active_stages
    assert result["error_code"] == ("provider" if stage == "image" else "timeout")
    assert {
        "vision": "Reference analysis",
        "prompt": "Prompt engineering",
        "image": "Image generation",
    }[stage] in result["error"]
    assert c.get(c.path + "/image").status_code == 404
    order = ["vision", "prompt", "image"]
    assert [x[0] for x in c.calls] == order[: order.index(stage) + 1]
    assert c.action().status_code == 409
    c.fail = None
    assert c.action(revision=1).status_code == 202
    assert c.state()["status"] == "ready"


def test_no_reference_support_still_uses_visual_notes(flow, monkeypatch):
    monkeypatch.setattr(provider.Cloudflare, "supports_reference", False)
    c = project(flow, True)
    c.action()
    assert c.state()["status"] == "ready"
    assert "visual_notes" in c.calls[1][1] and c.calls[-1][2] is None


def test_manual_editor_is_independent(flow):
    c = project(flow)
    edited = c.patch(
        c.path, headers=c.version, json={"content": {"headline": "Manual headline"}}
    ).json()
    assert c.action().status_code == 409
    c.version = {"If-Match": edited["updated_at"]}
    c.action()
    assert c.state()["status"] == "ready"
    assert c.get(c.path).json()["content"]["headline"] == "Manual headline"
    assert "Manual headline" not in str(c.calls)
    signin(c)
    assert c.get(c.path + "/workflow").status_code == 404
    assert c.action().status_code == 404
    c.cookies.clear()
    assert c.get(c.path + "/workflow").status_code == 401


def test_legacy_text_does_not_require_approval(flow):
    c = project(flow)
    c.db.execute(
        text(
            "INSERT INTO poster_workflows (poster_id,thread_id,revision,status,content) VALUES (:id,'legacy',2,'review',:content)"
        ),
        {"id": c.get(c.path).json()["id"], "content": '{"headline":"Legacy"}'},
    )
    assert c.state()["status"] == "idle"
    c.action(revision=2)
    assert c.state()["status"] == "ready"
    assert (
        c.db.scalar(
            text(
                "SELECT content->>'headline' FROM poster_workflows WHERE thread_id='legacy'"
            )
        )
        == "Legacy"
    )


def test_selected_only(flow):
    contact = add(
        flow, flow.path + "/contacts", type="phone", value="123456789", label="WhatsApp"
    )
    add(flow, flow.path + "/contacts", type="phone", value="987654321")
    flow.payload["selected_contact_ids"] = [contact]
    c = project(flow)
    c.action()
    assert c.calls[0][1]["brief"]["contacts"] == ["WhatsApp: 123456789"]
    assert "987654321" not in str(c.calls)
    assert "office@example.com" not in str(c.calls)


def test_corrupt_reference(flow, tmp_path):
    c = project(flow, True)
    next(tmp_path.iterdir()).write_bytes(b"not an image")
    c.action()
    assert c.state()["status"] == "failed" and not c.calls


def test_brief_change_invalidates_checkpoint(flow):
    c = project(flow)
    c.action()
    thread = c.db.scalar(
        text("select thread_id from poster_workflows where poster_id=:id"),
        {"id": int(c.path.split("/")[-1])},
    )
    assert c.patch(
        c.path, headers=c.version, json={"user_instructions": "New brief"}
    ).is_success
    assert c.state()["status"] == "idle"
    assert not c.db.scalar(
        text("select count(*) from checkpoints where thread_id=:t"), {"t": thread}
    )


def test_interrupted_job_recovery(flow, monkeypatch):
    c = project(flow)
    with monkeypatch.context() as patch:
        patch.setattr(routes, "run", lambda *args: None)
        first = c.action().json()
        assert c.state()["status"] == "generating"
        assert c.action().json() == first and not c.calls
    c.db.execute(
        text(
            "UPDATE poster_workflows SET updated_at=now()-interval '7 minutes' WHERE poster_id=:id"
        ),
        {"id": int(c.path.split("/")[-1])},
    )
    assert c.state()["status"] == "failed"
    c.action(revision=1)
    assert c.state()["status"] == "ready"


def test_csrf(flow):
    c = project(flow)
    del c.headers["X-PosterAI"]
    assert c.action().status_code == 403 and not c.calls


def test_unauthorized_reference_never_sent(owned, monkeypatch):
    vision_calls = Mock()
    monkeypatch.setattr(providers, "complete", vision_calls)
    c = project(owned, True)
    signin(c)
    assert c.action().status_code == 404 and not vision_calls.called


def test_storage_failure_before_vision(flow, tmp_path):
    c = project(flow, True)
    next(tmp_path.iterdir()).unlink()
    c.action()
    assert c.state()["error_code"] == "storage" and not c.calls


def test_unexpected_failure(flow, monkeypatch, caplog):
    c = project(flow)
    monkeypatch.setattr(
        providers, "complete", Mock(side_effect=RuntimeError("private-brief"))
    )
    c.action()
    assert c.state()["error_code"] == "workflow"
    assert "private-brief" not in caplog.text + str(c.state())


def test_existing_private_render_is_reused(flow):
    c = project(flow)
    c.action()
    original = c.get(c.path + "/image").content
    c.db.execute(
        text(
            "UPDATE poster_workflows SET status='approved', approved_at=now() WHERE poster_id=:id"
        ),
        {"id": c.get(c.path).json()["id"]},
    )
    c.calls.clear()
    assert c.state()["status"] == "ready"
    assert c.action(revision=1).json()["status"] == "ready"
    assert c.get(c.path + "/image").content == original and not c.calls


def test_optional_vision_configuration(flow, monkeypatch):
    monkeypatch.setattr(settings, "cloudflare_vision_model", "")
    c = project(flow)
    c.action()
    assert c.state()["status"] == "ready"
    c.calls.clear()
    c = project(flow, True)
    assert c.action().status_code == 503 and not c.calls


def test_overview_and_opt_in(flow):
    flow.payload.update(
        include_business_name=False, include_address=True, include_description=True
    )
    business = flow.get(flow.path).json()
    assert flow.patch(
        flow.path,
        headers={"If-Match": business["updated_at"]},
        json={"description": "Studio", "address": "Test Lane"},
    ).is_success
    c = project(flow)
    c.action()
    brief = c.calls[0][1]["brief"]
    assert (
        "brand_name" not in brief
        and brief["address"] == "Test Lane"
        and brief["description"] == "Studio"
    )
    overview = c.get("/api/posters/overview").json()
    assert (
        overview["total"]
        == overview["businesses"]
        == overview["success"]
        == len(overview["gallery"])
        == 1
    )
    signin(c)
    assert not c.get("/api/posters/overview").json()["gallery"]


@pytest.mark.parametrize("enabled", [True, False])
def test_company_snapshot(flow, enabled):
    from tests.test_business import upload

    c = flow
    b = c.get(c.path).json()
    assert c.patch(
        c.path,
        headers={"If-Match": b["updated_at"]},
        json={
            "category": "Print shop",
            "description": "Local",
            "address": "Studio Road",
        },
    ).is_success
    assert upload(c, c.path).is_success
    add(c, c.path + "/contacts", type="phone", value="+12025550114")
    c.payload.update(
        include_company_info=enabled,
        include_logo=not enabled,
        include_business_email=not enabled,
    )
    project(c)
    assert c.action().is_success
    brief = c.calls[0][1]["brief"]
    assert brief["reserve_logo_space"] is enabled
    assert len(brief["contacts"]) == (2 if enabled else 0)
    for k in ("category", "brand_name", "address", "description"):
        assert (k in brief) is enabled


def test_workspace_rejects_nondefault(flow):
    other = add(flow, "/api/businesses", name="Other")
    assert (
        flow.post(
            "/api/posters",
            json=flow.payload | {"business_id": other, "include_company_info": True},
        ).status_code
        == 422
    )


def test_overview_latest(flow):
    c = project(flow)
    c.fail = "prompt"
    c.action()

    def overview():
        return c.get("/api/posters/overview").json()

    assert overview()["gallery"][0]["outcome"] == "failed"
    assert overview()["failed"] == 1
    c.fail = None
    c.action(revision=1)
    assert overview()["total"] == overview()["success"] == 1
    assert overview()["failed"] == 0
    c.db.execute(
        text(
            "UPDATE poster_renders SET status='generating',storage_key=NULL WHERE poster_id=:id"
        ),
        {"id": int(c.path.split("/")[-1])},
    )
    assert overview()["gallery"][0]["outcome"] == "generating"
    assert (
        overview()["total"] == 1 and overview()["success"] == overview()["failed"] == 0
    )
