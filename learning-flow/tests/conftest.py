import os
import tempfile

import pytest

# PostgreSQL in CI, optional isolated SQLite for a quick local run.
if "DATABASE_URL" not in os.environ and "POSTGRES_PASSWORD" not in os.environ:
    os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from scripts.create_schema import main  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    main()


@pytest.fixture
def client():
    with TestClient(app) as instance:
        yield instance


@pytest.fixture
def data():
    return {"employee": "Elena Petrova", "department": "Analytics", "course": "SQL",
            "training_center": "Academy", "cost": "24000.00", "budget": "30000.00",
            "start_date": "2027-01-15", "duration_hours": 32, "reason": "Professional development"}
