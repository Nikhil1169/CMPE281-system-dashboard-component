"""Test setup: the whole dashboard runs in-process (stubs mounted, SQLite, in-memory Redis) with the
seeded demo data, so the API contract and WebSocket tests exercise the real code paths."""
import os
import pathlib

TEST_DB = pathlib.Path(__file__).parent / "_test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ.setdefault("STORAGE_DIR", str(pathlib.Path(__file__).parent / "_files"))
os.environ.setdefault("MEDIA_DIR", str(pathlib.Path(__file__).parent / "_media"))
os.environ["RATE_LIMIT"] = "100000"
os.environ["LOGIN_RATE_LIMIT"] = "100000"
os.environ["AUTO_SEED"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PW = "SafeNest2026!"


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


def _login(client, email):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="session")
def owner(client):
    return {"authorization": "Bearer " + _login(client, "maria@example.com")["accessToken"]}


@pytest.fixture(scope="session")
def owner2(client):
    return {"authorization": "Bearer " + _login(client, "james@example.com")["accessToken"]}


@pytest.fixture(scope="session")
def dev(client):
    return {"authorization": "Bearer " + _login(client, "dev@safenest.io")["accessToken"]}


@pytest.fixture(scope="session")
def staff(client):
    return {"authorization": "Bearer " + _login(client, "staff@safenest.io")["accessToken"]}


@pytest.fixture(scope="session")
def newowner(client):
    return {"authorization": "Bearer " + _login(client, "newowner@example.com")["accessToken"]}


def error_shape(r):
    """Every error uses one body (Table 14)."""
    e = r.json()["error"]
    assert set(e) == {"code", "message", "requestId", "details"}
    return e
