import os
import tempfile
from pathlib import Path

# Point the app at a throwaway database before anything imports app.database.
_db_dir = tempfile.mkdtemp(prefix="phoenix-workflow-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_db_dir, 'test.db').as_posix()}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def offline_settings(monkeypatch):
    """Ignore the developer's .env: no Groq key and no n8n webhook by default."""
    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "n8n_webhook_url", "")
    monkeypatch.setattr(settings, "n8n_webhook_secret", "")
    return settings


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def payload() -> dict:
    return {
        "full_name": "Rahul Sharma",
        "email": "rahul@example.com",
        "phone": "9876543210",
        "company_name": "Bright Smile",
        "business_type": "Dental clinic",
        "enquiry": "We need an AI chatbot and appointment reminder system.",
        "estimated_budget": "INR 40,000",
        "preferred_timeline": "Within one month",
    }
