import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.rag.stores.memory import InMemoryStore
from app.services import build_services
from tests.conftest import FakeLLM


@pytest.fixture
def client(settings, embedder):
    # An empty store makes build_services ingest the temp lessons on start-up.
    store = InMemoryStore(dim=embedder.dim, index_dir=settings.index_dir)
    services = build_services(settings, embedder=embedder, store=store, llm=FakeLLM())
    with TestClient(create_app(services=services)) as test_client:
        yield test_client


def test_health_reports_store_and_modes(client) -> None:
    body = client.get("/health").json()
    assert body["status"] == "healthy"
    assert body["store"] == "memory"
    assert body["chunks"] >= 3
    assert body["embedding_model"] == "fake-hashing-embedder"
    assert body["llm_mode"] == "groq" and body["llm_model"] == "fake-llm"


def test_subjects(client) -> None:
    assert client.get("/subjects").json() == ["dsa", "python", "sql"]


def test_search_with_filter(client) -> None:
    results = client.get("/search", params={"q": "add an item to a list", "k": 2}).json()
    assert results[0]["slug"] == "python/lists" and results[0]["n"] == 1
    filtered = client.get("/search", params={"q": "add an item to a list", "subject": "dsa"}).json()
    assert {r["subject"] for r in filtered} == {"dsa"}
    vector_only = client.get("/search", params={"q": "binary search", "mode": "vector"}).json()
    assert vector_only[0]["slug"] == "dsa/binary-search"


def test_search_validation(client) -> None:
    assert client.get("/search", params={"q": "x", "k": 0}).status_code == 422
    assert client.get("/search", params={"q": "x", "subject": "cooking"}).status_code == 422
    assert client.get("/search").status_code == 422


def test_chat_returns_answer_citations_and_steps(client) -> None:
    response = client.post("/chat", json={"message": "How do I add an item to a list?", "session_id": "abc-1"})
    assert response.status_code == 200
    body = response.json()
    assert "[1]" in body["answer"]
    assert body["citations"][0]["url"] == "https://laviyxlearn.com/python/lists"
    assert set(body["citations"][0]) == {"n", "title", "heading", "url", "snippet", "score"}
    assert [s["node"] for s in body["steps"]] == ["rewrite", "retrieve", "grade", "answer"]


def test_chat_validation(client) -> None:
    assert client.post("/chat", json={"message": "   ", "session_id": "a"}).status_code == 422
    assert client.post("/chat", json={"message": "hi", "session_id": "bad id!"}).status_code == 422
    assert client.post("/chat", json={"message": "hi", "session_id": "a", "subject": "cooking"}).status_code == 422
    ok = client.post("/chat", json={"message": "binary search", "session_id": "a", "subject": ""})
    assert ok.status_code == 200
