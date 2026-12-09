"""Tests for GET /health, with a fake database so no Postgres is needed."""

import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app

SETTINGS = Settings(database_url="postgresql://unused")


class FakeDb:
    def __init__(self, healthy: bool):
        self.healthy = healthy
        self.opened = False
        self.closed = False

    def open(self):
        self.opened = True

    def close(self):
        self.closed = True

    def ping(self):
        return self.healthy


def test_health_ok_when_database_answers():
    with TestClient(create_app(SETTINGS, FakeDb(healthy=True), retriever=object())) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_health_503_when_database_is_down():
    with TestClient(create_app(SETTINGS, FakeDb(healthy=False), retriever=object())) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "db": "error"}


def test_database_is_opened_at_startup_and_closed_at_shutdown():
    db = FakeDb(healthy=True)

    with TestClient(create_app(SETTINGS, db, retriever=object())):
        assert db.opened and not db.closed

    assert db.closed


def test_real_ping_fails_fast_when_nothing_listens():
    # Port 1 on localhost: nothing listens there, so the connection is refused at once.
    db = Database("postgresql://saathi:x@127.0.0.1:1/saathi", max_size=1)
    db.open()
    try:
        started = time.monotonic()
        assert db.ping() is False
        assert time.monotonic() - started < 5
    finally:
        db.close()
