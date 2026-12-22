from tests.legacy_app import settings
from tests.test_business import picture, signin


def test_private_photo(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "asset_root", tmp_path)
    c = client
    path = "/api/auth/photo"

    def upload(raw):
        return c.post(path, files={"file": ("photo.png", raw, "image/png")})

    assert c.get(path).status_code == 401
    signin(c)
    assert c.get(path).status_code == 204
    assert upload(b"fake").status_code == 422
    assert upload(b"x" * 5242881).status_code == 413
    assert upload(picture()).status_code == 204
    first = c.get(path)
    assert "no-store" in first.headers["cache-control"]
    assert first.content.startswith(b"\x89PNG")
    assert upload(picture()).status_code == 204
    assert len(list(tmp_path.glob("*.png"))) == 1
    signin(c)
    assert c.get(path + "?user_id=1").status_code == 204
    assert c.delete(path).status_code == 204
    assert len(list(tmp_path.glob("*.png"))) == 1
    assert upload(picture()).status_code == 204
    assert c.delete(path).status_code == 204
    assert c.get(path).status_code == 204
