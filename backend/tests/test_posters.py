import json

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from tests.legacy_app import settings
from tests.test_business import picture, signin, upload

ROOT = "/api/posters"


def add(c, path, **data):
    r = c.post(path, json=data)
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture()
def owned(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "asset_root", tmp_path)
    signin(client)
    b = add(
        client,
        "/api/businesses",
        name="Print",
        email="office@example.com",
        website="https://example.com",
    )
    client.path = f"/api/businesses/{b}"
    client.payload = {
        "business_id": b,
        "user_instructions": "Announce opening",
        "poster_format": "instagram_square",
        "width": 1080,
        "height": 1080,
    }
    return client


def post_image(c, raw):
    return c.post(
        ROOT + "/with-reference",
        data={"payload": json.dumps(c.payload)},
        files={"file": ("ref.png", raw, "image/png")},
    )


def test_authentication(client):
    assert client.get(ROOT).status_code == 401
    assert client.get(ROOT + "/1").status_code == 401
    assert client.post(ROOT, json={}).status_code == 401


def test_crud(owned):
    c = owned
    assert c.get(ROOT).json() == []
    key = add(c, ROOT, **c.payload)
    url = f"{ROOT}/{key}"
    row = c.get(url).json()
    assert (
        row["status"] == "draft"
        and row["selected_contacts"] == []
        and not row["include_logo"]
    )
    assert row["content"]["contact_details"] == "" and "office@example.com" not in str(
        row
    )
    version = {"If-Match": row["updated_at"]}
    assert c.patch(url, json={"title": "Old"}).status_code == 428
    r = c.patch(
        url,
        json={"title": "New", "content": {"headline": "Open", "offer": "Special"}},
        headers=version,
    )
    assert r.status_code == 200 and r.json()["content"]["brand_name"] == "Print"
    assert c.get(url).json()["content"]["headline"] == "Open"
    assert c.patch(url, json={"title": "stale"}, headers=version).status_code == 409
    assert c.delete(url, headers=version).status_code == 409
    add(c, ROOT, **c.payload)
    assert c.get(ROOT + "?limit=1&offset=1").json()[0]["title"] == "New"
    assert (
        c.delete(url, headers={"If-Match": r.json()["updated_at"]}).status_code == 204
    )
    assert c.get(url).status_code == 404


def test_cross_user(owned):
    c = owned
    asset = upload(c, c.path, "reference").json()["id"]
    url = ROOT + "/" + str(add(c, ROOT, **c.payload, reference_asset_id=asset))
    version = {"If-Match": c.get(url).json()["updated_at"]}
    signin(c)
    assert c.get(ROOT).json() == []
    assert c.get(url).status_code == 404
    assert c.patch(url, json={"title": "Bad"}, headers=version).status_code == 404
    assert c.delete(url, headers=version).status_code == 404
    assert c.post(ROOT, json=c.payload).status_code == 404
    new = add(c, "/api/businesses", name="Other")
    assert (
        c.post(
            ROOT, json=c.payload | {"business_id": new, "reference_asset_id": asset}
        ).status_code
        == 404
    )
    assert c.get(c.path + f"/assets/{asset}").status_code == 404


def test_selection(owned):
    c = owned
    branch = add(c, c.path + "/branches", name="West", email="west@example.com")
    other = add(c, c.path + "/branches", name="East")
    phone = add(
        c, c.path + "/contacts", type="phone", value="123456789", label="WhatsApp"
    )
    email = add(
        c,
        c.path + "/contacts",
        type="email",
        value="team@example.com",
        branch_id=branch,
    )
    logo = upload(c, c.path).json()["id"]
    assert (
        c.post(ROOT, json=c.payload | {"reference_asset_id": logo}).status_code == 422
    )
    for b in [None, other]:
        assert (
            c.post(
                ROOT, json=c.payload | {"branch_id": b, "selected_contact_ids": [email]}
            ).status_code
            == 422
        )
    key = add(
        c,
        ROOT,
        **c.payload,
        branch_id=branch,
        selected_contact_ids=[phone, email],
        include_website=True,
        include_logo=True,
        include_branch_email=True,
    )
    url = f"{ROOT}/{key}"
    row = c.get(url).json()
    assert len(row["selected_contacts"]) == 4 and row["include_logo"]
    assert "WhatsApp" in row["content"][
        "contact_details"
    ] and "office@example.com" not in str(row)
    assert c.delete(c.path + f"/branches/{branch}").is_success
    assert c.get(url).json()["branch_id"] is None
    assert c.get(url).json()["selected_contacts"] == row["selected_contacts"]
    assert c.delete(c.path).is_success and c.get(url).status_code == 404


def test_other_business(owned):
    c = owned
    b = add(c, "/api/businesses", name="Other")
    branch = add(c, f"/api/businesses/{b}/branches", name="Other branch")
    contact = add(c, f"/api/businesses/{b}/contacts", type="phone", value="123456789")
    assert c.post(ROOT, json=c.payload | {"branch_id": branch}).status_code == 404
    assert (
        c.post(ROOT, json=c.payload | {"selected_contact_ids": [contact]}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "change",
    [
        {"width": 1200},
        {"height": 0},
        {"poster_format": "other"},
        {"width": 5000, "height": 5000, "poster_format": "custom"},
        {"user_id": 123},
        {"status": "completed"},
        {"include_logo": True},
        {"user_instructions": " "},
        {"user_instructions": "bad\0value"},
        {"selected_contact_ids": [1, 1]},
        {"include_branch_email": True},
    ],
)
def test_validation(owned, change):
    assert owned.post(ROOT, json=owned.payload | change).status_code == 422


def test_image(owned, tmp_path, monkeypatch):
    c = owned
    c.payload.update(user_instructions="", voice_transcription="Edited transcript")
    assert post_image(c, b"not PNG").status_code == 422
    with monkeypatch.context() as patch:
        patch.setattr(settings, "asset_max_bytes", 20)
        assert post_image(c, picture()).status_code == 413
    assert not list(tmp_path.iterdir()) and not c.get(ROOT).json()
    r = post_image(c, picture())
    assert r.status_code == 201
    asset = r.json()["reference_asset_id"]
    assert c.get(c.path + f"/assets/{asset}").status_code == 200
    assert c.delete(c.path + f"/assets/{asset}").is_success
    assert c.get(ROOT + "/" + str(r.json()["id"])).json()["reference_asset_id"] is None


def test_failure(owned, monkeypatch, tmp_path):
    c = owned
    original = Session.commit

    def fail(db):
        if db.identity_map:
            raise OperationalError(None, None, Exception("private"))
        original(db)

    monkeypatch.setattr(Session, "commit", fail)
    r = post_image(c, picture())
    assert (
        r.status_code == 503
        and "private" not in r.text
        and not list(tmp_path.iterdir())
    )


def test_csrf(owned):
    assert (
        owned.post(ROOT, json=owned.payload, headers={"x-posterai": ""}).status_code
        == 403
    )


@pytest.mark.parametrize(
    ("preset", "width", "height"),
    [
        ("instagram_portrait", 1080, 1350),
        ("instagram_square", 1080, 1080),
        ("instagram_story", 1080, 1920),
        ("whatsapp", 1080, 1080),
        ("a4", 2480, 3508),
        ("custom", 4000, 4000),
    ],
)
def test_preset_round_trip(owned, preset, width, height):
    c = owned
    payload = c.payload | {"poster_format": preset, "width": width, "height": height}
    result = c.post(ROOT, json=payload)
    assert result.status_code == 201
    saved = c.get(ROOT + "/" + str(result.json()["id"])).json()
    assert (saved["poster_format"], saved["width"], saved["height"]) == (
        preset,
        width,
        height,
    )


def test_shared_reference_and_filter(owned):
    c = owned
    first = post_image(c, picture()).json()
    key = add(c, ROOT, **c.payload, reference_asset_id=first["reference_asset_id"])
    other = add(c, "/api/businesses", name="Other")
    assert c.get(ROOT + f"?business_id={other}").json() == []
    url = f"{ROOT}/{first['id']}"
    headers = {"If-Match": first["updated_at"]}
    for edit in [
        {"business_id": other},
        {"status": "completed"},
        {"content": {"unexpected": True}},
    ]:
        assert c.patch(url, json=edit, headers=headers).status_code == 422
    assert c.delete(url, headers=headers).status_code == 204
    assert (
        c.get(ROOT + f"/{key}").json()["reference_asset_id"]
        == first["reference_asset_id"]
    )
    assert c.get(c.path + f"/assets/{first['reference_asset_id']}").is_success
