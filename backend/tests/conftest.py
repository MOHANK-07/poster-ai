from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.auth import mail

PASSWORD = "Str0ng-example-password"
NEW = "Another-Password-234"
API = "/api/auth/"


@pytest.fixture()
def client(monkeypatch):
    from tests.legacy_app import app, settings

    inbox = Mock()
    monkeypatch.setattr(mail, "deliver", inbox)
    with (
        TestClient(
            app,
            base_url="https://testserver",
            headers={
                "Origin": str(settings.frontend_url).rstrip("/"),
                "X-PosterAI": "1",
            },
        ) as c,
        app.state.engine.connect() as conn,
    ):
        tx = conn.begin()
        app.state.sessions = sessionmaker(
            conn, join_transaction_mode="create_savepoint"
        )
        c.inbox = inbox
        c.db = conn
        c.username = "test" + uuid4().hex[:12]
        c.email = c.username + "@example.com"
        c.register = {
            "email": c.email,
            "username": c.username,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        }
        c.login = {"identifier": c.username, "password": PASSWORD}
        try:
            yield c
        finally:
            tx.rollback()
