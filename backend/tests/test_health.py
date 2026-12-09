from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_only_the_status(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODEL", "google/gemma-4-26b-a4b-it:free")

    response = client.get("/api/health")

    assert response.status_code == 200
    # No model name, no other setting: anyone can call this route.
    assert response.json() == {"status": "ok"}
