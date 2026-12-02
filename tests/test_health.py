from unittest.mock import MagicMock

import psycopg
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_ok(monkeypatch):
    connection_mock = MagicMock()
    monkeypatch.setattr(psycopg, "connect", lambda *args, **kwargs: connection_mock)
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_returns_503_when_database_unavailable(monkeypatch):
    def fake_connect(*args, **kwargs):
        raise HTTPException(status_code=503, detail="connection failed")

    monkeypatch.setattr("psycopg.connect", fake_connect)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"detail": "connection failed"}
