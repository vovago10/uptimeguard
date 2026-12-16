import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="uptimeguard_tests_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["HEALTH_CHECK_ENABLED"] = "false"
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 32
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_CHAT_ID"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["NOTIFY_ASYNC"] = "false"
os.environ["TELEGRAM_POLLING"] = "false"
os.environ["ML_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

assert settings.database_url.startswith("sqlite"), "тести мають працювати лише на тимчасовій SQLite"


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


def register(client, email, role="admin", password="secret123"):
    r = client.post("/api/auth/register", json={"email": email, "fullName": "Test User", "password": password, "role": role})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]


@pytest.fixture()
def admin(client):
    return register(client, "admin@test.local", "admin")


@pytest.fixture()
def devops(client):
    return register(client, "devops@test.local", "devops")
