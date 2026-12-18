import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_client(tmp_path, password=""):
    settings = Settings(
        api_key="test-key",
        dashboard_password=password,
        database_url=f"sqlite:///{tmp_path}/test.db",
        display_tz="America/New_York",
        ntfy_topic="",
        ntfy_server="https://ntfy.sh",
    )
    return TestClient(create_app(settings))


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


KEY = {"X-API-Key": "test-key"}


def job(**overrides):
    data = {
        "device": "washer-1",
        "job_start": "2027-06-03T13:12:00Z",
        "job_end": "2027-06-03T14:46:00Z",
        "run_minutes": 94,
        "gallons": 212.4,
        "engine_hours_total": 41.7,
    }
    data.update(overrides)
    return data
