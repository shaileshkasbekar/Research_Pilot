"""API integration tests: auth, authorization, research lifecycle, report export."""
import uuid

import pytest
from fastapi.testclient import TestClient

import app.graph.builder as builder
import app.routes.research as research_routes
from app.main import app
from app.services.research_runner import run_research


@pytest.fixture
def client(monkeypatch, fake_graph):
    # Run research synchronously with the fake graph instead of a background thread.
    monkeypatch.setattr(builder, "_graph", fake_graph)
    monkeypatch.setattr(research_routes, "submit_research", run_research)
    with TestClient(app) as c:
        yield c


def register(client, email=None):
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "full_name": "Test User", "password": "supersecret1"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, email


def test_health(client):
    body = client.get("/api/health").json()
    assert body["database"] == "ok"


def test_register_login_me(client):
    headers, email = register(client)
    assert client.get("/api/auth/me", headers=headers).json()["email"] == email
    assert client.post("/api/auth/login", json={"email": email, "password": "wrongpass"}).status_code == 401
    ok = client.post("/api/auth/login", json={"email": email.upper(), "password": "supersecret1"})
    assert ok.status_code == 200
    dup = client.post("/api/auth/register", json={"email": email, "full_name": "X", "password": "supersecret1"})
    assert dup.status_code == 409


def test_validation_and_auth_required(client):
    assert client.get("/api/research").status_code == 401
    headers, _ = register(client)
    r = client.post("/api/research", json={"topic": "short"}, headers=headers)
    assert r.status_code == 422 and "topic" in r.json()["detail"]
    weak = client.post("/api/auth/register", json={"email": "a@b.co", "full_name": "A", "password": "123"})
    assert weak.status_code == 422


def test_research_lifecycle_and_report_export(client):
    headers, _ = register(client)
    r = client.post("/api/research", json={"topic": "Growth of solar energy worldwide", "depth": "quick"}, headers=headers)
    assert r.status_code == 202, r.text
    pid = r.json()["id"]

    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert detail["status"] == "completed", detail["error_message"]
    assert detail["report_available"]
    assert len(detail["questions"]) == 3 and detail["sources"] and detail["claims"]
    assert all(c["verification"] for c in detail["claims"])
    assert detail["metrics"]["sources"] == len(detail["sources"])

    report = client.get(f"/api/research/{pid}/report", headers=headers).json()
    assert report["version"] == 1 and report["content"]["references"]

    pdf = client.get(f"/api/research/{pid}/report/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    md = client.get(f"/api/research/{pid}/report/markdown", headers=headers)
    assert md.status_code == 200 and "## References" in md.text

    history = client.get("/api/research", headers=headers).json()
    assert history["total"] == 1
    assert history["items"][0]["id"] == pid and history["items"][0]["report_available"]

    # Authorization: another user cannot see this project.
    other, _ = register(client)
    assert client.get(f"/api/research/{pid}", headers=other).status_code == 404
    assert client.get(f"/api/research/{pid}/report/pdf", headers=other).status_code == 404

    assert client.delete(f"/api/research/{pid}", headers=headers).status_code == 204
    assert client.get(f"/api/research/{pid}", headers=headers).status_code == 404


def test_human_in_the_loop_approval(client):
    headers, _ = register(client)
    r = client.post(
        "/api/research",
        json={"topic": "Growth of solar energy worldwide", "require_plan_approval": True},
        headers=headers,
    )
    pid = r.json()["id"]
    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert detail["status"] == "awaiting_approval" and len(detail["questions"]) == 3

    edited = [{"question": "How fast is global solar capacity growing?", "search_queries": ["solar capacity 2023"]}]
    done = client.post(f"/api/research/{pid}/approve", json={"questions": edited}, headers=headers).json()
    assert done["status"] == "completed", done["error_message"]
    assert [q["question"] for q in done["questions"]] == [edited[0]["question"]]
    again = client.post(f"/api/research/{pid}/approve", json={}, headers=headers)
    assert again.status_code == 409
