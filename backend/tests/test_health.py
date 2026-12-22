from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from tests.legacy_app import app, settings


def test_postgres_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "connected"}


def test_db_error_is_sanitized(monkeypatch):
    def unavailable():
        raise OperationalError(None, None, Exception("private connection details"))

    with TestClient(app) as client:
        monkeypatch.setattr(app.state.engine, "connect", unavailable)
        response = client.get("/api/health")
        assert response.status_code == 503
        assert response.json() == {"status": "degraded", "database": "unavailable"}


def test_cors():
    with TestClient(app) as client:
        origin = str(settings.frontend_url).rstrip("/")
        allowed = client.get("/api/health", headers={"Origin": origin})
        denied = client.get(
            "/api/health", headers={"Origin": "https://invalid.example"}
        )
        assert allowed.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-origin" not in denied.headers
