import os
import tempfile
from pathlib import Path

# Point the app at a throwaway database before anything imports app.database.
_db_dir = tempfile.mkdtemp(prefix="phoenix-research-tests-")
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


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def settings(monkeypatch):
    """Settings with fake keys, so tests never depend on the local .env."""
    current = get_settings()
    monkeypatch.setattr(current, "groq_api_key", "test-groq")
    monkeypatch.setattr(current, "tavily_api_key", "test-tavily")
    return current
