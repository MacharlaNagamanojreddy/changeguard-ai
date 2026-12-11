from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_session
from app.main import app

client = TestClient(app)


class FakeSession:
    def __init__(self, error: Exception | None = None):
        self.error = error

    def execute(self, _statement):
        if self.error:
            raise self.error


def ready_with(session: FakeSession):
    app.dependency_overrides[get_session] = lambda: session
    try:
        return client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()


def test_live_does_not_need_a_database():
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}


def test_ready_when_database_answers():
    response = ready_with(FakeSession())
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_not_ready_without_leaking_connection_details():
    error = OperationalError("SELECT 1", {}, Exception("password failed for user secret"))
    response = ready_with(FakeSession(error))
    assert response.status_code == 503
    assert "secret" not in response.text
