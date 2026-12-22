from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from tests.legacy_app import settings

ROOT = "/api/businesses"
PHONE = {"type": "phone", "value": "+1 (202) 555-0114"}
EMAIL = {"type": "email", "value": "team@example.com"}


def signin(c):
    name = "u" + uuid4().hex[:12]
    email = name + "@example.com"
    assert (
        c.post(
            "/api/auth/register", json=c.register | {"username": name, "email": email}
        ).status_code
        == 201
    )
    assert c.post(
        "/api/auth/verify-email",
        json={"email": email, "otp": c.inbox.call_args.args[-1]},
    ).is_success
    assert c.post("/api/auth/login", json=c.login | {"identifier": name}).is_success


@pytest.fixture()
def account(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "asset_root", tmp_path)
    signin(client)
    return client


def create(c, path=ROOT, body=None):
    r = c.post(path, json=body or {"name": "Studio"})
    assert r.status_code == 201, r.text
    return path + "/" + str(r.json()["id"])


def picture(fmt="PNG"):
    buffer = BytesIO()
    Image.new("RGB", (24, 24), "green").save(buffer, fmt)
    return buffer.getvalue()


def upload(c, path, kind="logo", name="image.png", content=None, mime="image/png"):
    return c.post(
        path + "/assets",
        data={"kind": kind},
        files={"file": (name, picture() if content is None else content, mime)},
    )


def test_protected(client):
    assert client.get(ROOT).status_code == 401
    assert client.post(ROOT, json={"name": "Studio"}).status_code == 401
    assert upload(client, ROOT + "/1").status_code == 401


def test_businesses(account):
    c = account
    assert c.post(ROOT, json={"name": "Studio", "user_id": 1}).status_code == 422
    assert c.post(ROOT, json={"name": " "}).status_code == 422
    a = create(c)
    b = create(
        c, body={"name": "Shop", "address": "Main", "website": "https://example.com"}
    )
    assert len(c.get(ROOT).json()) == 2
    assert c.get(ROOT + "?offset=1&limit=1").json()[0]["name"] == "Shop"
    assert c.get(a).json()["is_default"]
    assert c.patch(b + "/default").json()["is_default"]
    assert not c.get(a).json()["is_default"]
    version = c.get(b).json()["updated_at"]
    r = c.patch(b, json={"name": "Updated"}, headers={"If-Match": version})
    assert r.status_code == 200 and r.json()["address"] == "Main"
    assert (
        c.patch(b, json={"name": "Older"}, headers={"If-Match": version}).status_code
        == 409
    )
    assert c.delete(b).status_code == 204
    assert c.delete(b).status_code == 404
    assert c.get(a).json()["is_default"]
    assert (
        c.patch(a, json={"name": "no"}, headers={"x-posterai": ""}).status_code == 403
    )


def test_nested(account):
    c = account
    a = create(c)
    first = create(c, a + "/branches")
    second = create(c, a + "/branches", {"name": "Second", "address": "Side"})
    assert c.get(a).json()["branch_count"] == 2
    assert c.patch(second, json={"is_primary": True}).json()["is_primary"]
    assert not c.get(first).json()["is_primary"]
    branch_id = c.get(second).json()["id"]
    global_contact = create(c, a + "/contacts", PHONE | {"is_primary": True})
    another = create(
        c, a + "/contacts", {"type": "phone", "value": "123456789", "is_primary": True}
    )
    assert not c.get(global_contact).json()["is_primary"]
    assert c.post(a + "/contacts", json=PHONE).status_code == 409
    local = create(c, a + "/contacts", EMAIL | {"branch_id": branch_id})
    assert c.patch(local, json={"label": "Support"}).json()["label"] == "Support"
    assert c.delete(second).status_code == 204
    assert c.get(first).json()["is_primary"]
    assert c.get(local).status_code == 404
    assert c.get(global_contact).is_success
    assert c.delete(another).status_code == 204


@pytest.mark.parametrize(
    "data",
    [
        {"type": "phone", "value": "bad"},
        {"type": "email", "value": "invalid"},
        {"type": "fax", "value": "012345678"},
    ],
)
def test_contact_validation(account, data):
    assert account.post(create(account) + "/contacts", json=data).status_code == 422


def test_scope(account):
    c = account
    a, b = create(c), create(c)
    branch = create(c, b + "/branches")
    branch_id = c.get(branch).json()["id"]
    contact = create(c, a + "/contacts", PHONE)
    assert (
        c.post(a + "/contacts", json=EMAIL | {"branch_id": branch_id}).status_code
        == 404
    )
    assert c.patch(contact, json={"branch_id": branch_id}).status_code == 404
    assert c.patch(branch.replace(b, a), json={"name": "Other"}).status_code == 404


def test_isolation(account):
    c = account
    a = create(c)
    branch = create(c, a + "/branches")
    contact = create(c, a + "/contacts", PHONE)
    asset = a + "/assets/" + str(upload(c, a).json()["id"])
    signin(c)
    assert c.get(ROOT).json() == []
    b = create(c)
    for path in (
        a,
        branch,
        contact,
        asset,
        branch.replace(a, b),
        contact.replace(a, b),
        asset.replace(a, b),
    ):
        assert c.get(path).status_code == 404
        assert c.delete(path).status_code == 404
        if "/assets/" not in path:
            assert c.patch(path, json={}).status_code == 404
    for group, data in [("branches", {"name": "Branch"}), ("contacts", EMAIL)]:
        assert c.get(a + "/" + group).status_code == 404
        assert c.post(a + "/" + group, json=data).status_code == 404
    assert c.get(a + "/assets").status_code == 404
    assert upload(c, a).status_code == 404
    assert c.patch(a + "/default").status_code == 404


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_asset_lifecycle(account, tmp_path, fmt):
    c = account
    a = create(c)
    r = upload(c, a, content=picture(fmt), mime="image/" + fmt.lower())
    assert r.status_code == 201 and "storage_key" not in r.text
    url = a + "/assets/" + str(r.json()["id"])
    assert Image.open(BytesIO(c.get(url).content)).format == "PNG"
    assert c.get(a).json()["logo_id"] == r.json()["id"]
    assert upload(c, a).is_success
    assert c.get(url).status_code == 404
    assert upload(c, a, "secondary_logo").is_success
    ref = upload(c, a, "reference").json()
    assert len(c.get(a + "/assets").json()) == 3
    assert c.delete(a + "/assets/" + str(ref["id"])).status_code == 204
    assert len(list(tmp_path.iterdir())) == 2
    assert c.delete(a).is_success and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "options",
    [
        {"name": "../file.png"},
        {"name": "..\\file.png"},
        {"mime": "image/svg+xml"},
        {"mime": "image/jpeg"},
        {"content": b"<svg/>"},
        {"content": picture()[:30]},
    ],
)
def test_invalid_images(account, options, tmp_path):
    assert upload(account, create(account), **options).status_code == 422
    assert not list(tmp_path.iterdir())


def test_limits(account, monkeypatch, tmp_path):
    a = create(account)
    monkeypatch.setattr(settings, "asset_max_bytes", 30)
    assert upload(account, a).status_code == 413
    monkeypatch.setattr(settings, "asset_max_bytes", 500)
    bad = tmp_path / "file"
    bad.touch()
    monkeypatch.setattr(settings, "asset_root", bad)
    r = upload(account, a)
    assert r.status_code == 503 and str(tmp_path) not in r.text


def test_failed_replace(account, monkeypatch, tmp_path):
    c = account
    a = create(c)
    upload(c, a)
    before = list(tmp_path.iterdir())
    original = Session.commit

    def fail(db):
        if db.new:
            raise OperationalError(None, None, Exception("private"))
        original(db)

    monkeypatch.setattr(Session, "commit", fail)
    assert upload(c, a).status_code == 503
    assert list(tmp_path.iterdir()) == before


def test_branch_removal_preserves_business_and_other_assets(account):
    c = account
    a, b = create(c), create(c)
    branch = create(c, a + "/branches", {"name": "South", "address": "Other street"})
    assert c.get(a).json()["address"] is None
    first = upload(c, a, "reference").json()["id"]
    second = upload(c, b).json()["id"]
    assert c.delete(branch).is_success
    assert c.get(f"{a}/assets/{first}").is_success
    assert c.delete(a).is_success
    assert c.get(f"{b}/assets/{second}").is_success
    assert c.get(b).json()["is_default"]


def test_contact_move(account):
    c = account
    a = create(c)
    branch = create(c, a + "/branches")
    item = create(c, a + "/contacts", EMAIL)
    key = c.get(branch).json()["id"]
    assert c.patch(item, json={"branch_id": key}).json()["branch_id"] == key
    assert c.patch(item, json={"branch_id": None}).json()["branch_id"] is None
    assert c.delete(branch).is_success
    assert c.get(item).is_success
