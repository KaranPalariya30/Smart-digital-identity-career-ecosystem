import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/talent-test.db"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

# token -> what the auth service's /me would answer
USERS = {
    "student": {"id": 7, "name": "Asha Verma", "role": "STUDENT"},
    "other": {"id": 8, "name": "Ravi Singh", "role": "STUDENT"},
    "recruiter": {"id": 3, "name": "Rec", "role": "RECRUITER"},
    "admin": {"id": 1, "name": "Admin", "role": "ADMIN"},
}


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def fake_auth_service(monkeypatch):
    def get(url, headers, timeout):
        user = USERS.get(headers["Authorization"].removeprefix("Bearer "))
        return httpx.Response(200, json=user) if user else httpx.Response(401, json={})

    monkeypatch.setattr(httpx, "get", get)


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session
