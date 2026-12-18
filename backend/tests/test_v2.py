"""Tests for ResearchPilot 2.0 features: follow-up research, report comparison,
knowledge graph, DOCX export, live updates (SSE), statistics, evaluation results,
account management, rate limiting, SSRF protection, source evaluation,
multi-perspective analysis and database migrations."""
import json
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

import app.graph.builder as builder
import app.routes.research as research_routes
from app.agents.perspectives import PerspectiveAnalysis, clean_perspectives
from app.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import create_access_token, create_stream_token
from app.main import app
from app.services.report_compare import compare_reports
from app.services.research_runner import run_research
from app.tools.credibility import classify_source_type, evaluate_source
from app.tools.url_safety import UnsafeURLError, assert_public_url

TOPIC = "Growth of solar energy worldwide"


@pytest.fixture
def client(monkeypatch, fake_graph):
    monkeypatch.setattr(builder, "_graph", fake_graph)
    monkeypatch.setattr(research_routes, "submit_research", run_research)
    with TestClient(app) as c:
        yield c


def register(client):
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "full_name": "Test User", "password": "supersecret1"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, email, r.json()["user"]["id"]


def completed_project(client, headers) -> int:
    r = client.post("/api/research", json={"topic": TOPIC, "depth": "quick"}, headers=headers)
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "completed", r.json()["error_message"]
    return r.json()["id"]


# ---------------------------------------------------------------- research features
def test_report_contains_perspectives_gap_analysis_and_snapshot(client):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert detail["perspectives"]["technical"]["summary"]
    # Every new source carries the multi-factor evaluation and the author from the page.
    src = detail["sources"][0]
    assert src["evaluation"]["factors"].keys() >= {"domain", "recency", "author", "source_type", "evidence_quality", "independence"}
    assert src["author"] == "Jane Analyst"

    content = client.get(f"/api/research/{pid}/report", headers=headers).json()["content"]
    assert "[77]" not in json.dumps(content["perspectives"])  # invented citation removed
    assert content["gap_analysis"]["questions"] and {"coverage", "claims"} <= content["gap_analysis"]["questions"][0].keys()
    assert len(content["claims_snapshot"]) == len(detail["claims"])
    md = client.get(f"/api/research/{pid}/report/markdown", headers=headers).text
    assert "## Multi-Perspective Analysis" in md and "Evidence coverage" in md


def test_follow_up_research_creates_new_version_with_changes(client):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    before = client.get(f"/api/research/{pid}", headers=headers).json()

    r = client.post(f"/api/research/{pid}/follow-up", json={"questions": ["Which storage options help solar adoption?"]}, headers=headers)
    assert r.status_code == 202, r.text
    after = r.json()
    assert after["status"] == "completed", after["error_message"]
    assert after["follow_up_round"] == 1 and after["follow_up"]["status"] == "completed"
    assert len(after["questions"]) == len(before["questions"]) + 1
    assert len(after["sources"]) > len(before["sources"])  # new evidence was searched for
    assert after["metrics"]["follow_up_rounds"][0]["sources_added"] > 0

    versions = client.get(f"/api/research/{pid}/reports", headers=headers).json()
    assert [(v["version"], v["origin"]) for v in versions] == [(2, "follow_up"), (1, "initial")]
    latest = client.get(f"/api/research/{pid}/report", headers=headers).json()
    assert latest["changes"]["previous_version"] == 1
    assert latest["changes"]["summary"]["sources_added"] > 0
    assert latest["content"]["changes"]["lines"]

    diff = client.get(
        "/api/reports/compare",
        params={"base_project_id": pid, "base_version": 1, "target_project_id": pid, "target_version": 2},
        headers=headers,
    ).json()
    assert diff["claims_available"] and diff["summary"]["claims_added"] > 0
    assert diff["base"]["version"] == 1 and diff["target"]["origin"] == "follow_up"

    # Re-asking an already researched question is rejected.
    dup = client.post(f"/api/research/{pid}/follow-up", json={"questions": ["Which storage options help solar adoption?"]}, headers=headers)
    assert dup.status_code == 422


def test_follow_up_requires_completed_project_and_respects_limit(client, monkeypatch):
    headers, _, _ = register(client)
    r = client.post("/api/research", json={"topic": TOPIC, "require_plan_approval": True}, headers=headers)
    pid = r.json()["id"]
    assert client.post(f"/api/research/{pid}/follow-up", json={"questions": ["A new question?"]}, headers=headers).status_code == 409

    done = completed_project(client, headers)
    monkeypatch.setattr(get_settings(), "max_follow_ups_per_project", 0)
    assert client.post(f"/api/research/{done}/follow-up", json={"questions": ["A new question?"]}, headers=headers).status_code == 429


def test_compare_two_projects_and_authorization(client):
    headers, _, _ = register(client)
    a, b = completed_project(client, headers), completed_project(client, headers)
    diff = client.get("/api/reports/compare", params={"base_project_id": a, "target_project_id": b}, headers=headers)
    assert diff.status_code == 200 and "summary" in diff.json()
    other, _, _ = register(client)
    assert client.get("/api/reports/compare", params={"base_project_id": a, "target_project_id": b}, headers=other).status_code == 404


def test_knowledge_graph_progress_logs_and_docx(client):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    graph = client.get(f"/api/research/{pid}/graph", headers=headers).json()
    types = {n["type"] for n in graph["nodes"]}
    assert {"topic", "question", "claim", "source"} <= types
    ids = {n["id"] for n in graph["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])
    assert graph["stats"]["edges"].get("supports", 0) > 0

    progress = client.get(f"/api/research/{pid}/progress", headers=headers).json()
    assert progress["percent"] == 100 and progress["counts"]["claims"] > 0

    logs = client.get(f"/api/research/{pid}/logs", params={"after_id": 0}, headers=headers).json()
    assert logs and all(entry["level"] != "debug" for entry in logs)
    newer = client.get(f"/api/research/{pid}/logs", params={"after_id": logs[-1]["id"]}, headers=headers).json()
    assert newer == []

    docx = client.get(f"/api/research/{pid}/report/docx", headers=headers)
    assert docx.status_code == 200 and docx.content[:2] == b"PK"  # .docx is a zip archive


def test_history_pagination_search_and_filter(client):
    headers, _, _ = register(client)
    for _ in range(3):
        completed_project(client, headers)
    page = client.get("/api/research", params={"page": 1, "page_size": 2}, headers=headers).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    page2 = client.get("/api/research", params={"page": 2, "page_size": 2}, headers=headers).json()
    assert len(page2["items"]) == 1
    assert client.get("/api/research", params={"q": "solar"}, headers=headers).json()["total"] == 3
    assert client.get("/api/research", params={"q": "quantum"}, headers=headers).json()["total"] == 0
    assert client.get("/api/research", params={"status": "failed"}, headers=headers).json()["total"] == 0


# ---------------------------------------------------------------- live updates
def test_sse_stream_sends_progress_logs_and_done(client):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    token = client.post(f"/api/research/{pid}/stream-token", headers=headers).json()["token"]
    r = client.get(f"/api/research/{pid}/events", params={"token": token})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert "event: progress" in r.text and "event: logs" in r.text and "event: done" in r.text


def test_stream_tokens_are_scoped(client):
    headers, _, user_id = register(client)
    pid = completed_project(client, headers)
    other_pid = completed_project(client, headers)
    token = create_stream_token(user_id, pid)
    # Token for another project, an access token, and garbage are all rejected.
    assert client.get(f"/api/research/{other_pid}/events", params={"token": token}).status_code == 401
    access = create_access_token(user_id)
    assert client.get(f"/api/research/{pid}/events", params={"token": access}).status_code == 401
    assert client.get(f"/api/research/{pid}/events", params={"token": "not-a-real-token"}).status_code == 401
    # A stream token cannot be used as a bearer token for the API.
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    # Another user cannot even request a stream token.
    other, _, _ = register(client)
    assert client.post(f"/api/research/{pid}/stream-token", headers=other).status_code == 404


# ---------------------------------------------------------------- statistics
def test_dashboard_and_usage_reflect_real_data(client):
    headers, _, _ = register(client)
    empty = client.get("/api/stats/dashboard", headers=headers).json()
    assert empty["projects"]["total"] == 0 and empty["duration"]["average_seconds"] is None
    pid = completed_project(client, headers)
    stats = client.get("/api/stats/dashboard", headers=headers).json()
    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert stats["projects"]["completed"] == 1
    assert stats["claims"]["total"] == len(detail["claims"])
    assert stats["sources"]["total"] == len(detail["sources"])
    assert sum(d["started"] for d in stats["activity"]) == 1
    usage = client.get("/api/stats/usage", headers=headers).json()
    assert usage["used_last_24h"] == 1 and usage["remaining_today"] == usage["daily_limit"] - 1


def test_eval_results_empty_then_real_file(client):
    headers, _, _ = register(client)
    folder = Path(os.environ["EVAL_RESULTS_DIR"])
    for f in folder.glob("eval-*.json") if folder.exists() else []:
        f.unlink()
    assert client.get("/api/eval/results", headers=headers).json()["runs"] == []
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "eval-20260101-000000.json").write_text(
        json.dumps({"timestamp": "2026-01-01T00:00:00", "verification": {"verification_accuracy": 0.8, "cases": [{"claim": "x"}]}}),
        encoding="utf-8",
    )
    runs = client.get("/api/eval/results", headers=headers).json()["runs"]
    assert runs[0]["verification"] == {"verification_accuracy": 0.8} and runs[0]["research"] is None


# ---------------------------------------------------------------- account management & security
def test_profile_password_change_and_account_deletion(client):
    headers, email, _ = register(client)
    assert client.patch("/api/auth/me", json={"full_name": "  New Name "}, headers=headers).json()["full_name"] == "New Name"
    bad = client.post("/api/auth/me/password", json={"current_password": "wrong-pass", "new_password": "anotherpass1"}, headers=headers)
    assert bad.status_code == 400
    ok = client.post("/api/auth/me/password", json={"current_password": "supersecret1", "new_password": "anotherpass1"}, headers=headers)
    assert ok.status_code == 204
    assert client.post("/api/auth/login", json={"email": email, "password": "anotherpass1"}).status_code == 200

    pid = completed_project(client, headers)
    wrong = client.request("DELETE", "/api/auth/me", json={"password": "supersecret1"}, headers=headers)
    assert wrong.status_code == 400
    gone = client.request("DELETE", "/api/auth/me", json={"password": "anotherpass1"}, headers=headers)
    assert gone.status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": "anotherpass1"}).status_code == 401
    # The user's research was deleted with the account.
    new_headers, _, _ = register(client)
    assert client.get(f"/api/research/{pid}", headers=new_headers).status_code == 404


def test_login_rate_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 3)
    limiter.reset()
    try:
        codes = [client.post("/api/auth/login", json={"email": "x@example.com", "password": "nopenope"}).status_code for _ in range(4)]
        assert codes[:3] == [401, 401, 401] and codes[3] == 429
        r = client.post("/api/auth/login", json={"email": "x@example.com", "password": "nopenope"})
        assert int(r.headers["Retry-After"]) >= 1
    finally:
        limiter.reset()


def test_ssrf_guard_blocks_internal_destinations():
    public = lambda _host: ["93.184.216.34"]  # noqa: E731
    assert_public_url("https://example.com/page", resolver=public)
    for url in (
        "http://127.0.0.1/admin",
        "http://localhost:8000/api",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "http://user:pass@example.com/",
        "http://example.com:22/",
        "http://printer.local/",
    ):
        with pytest.raises(UnsafeURLError):
            assert_public_url(url, resolver=public)
    # A public-looking name that resolves to a private address is blocked too.
    with pytest.raises(UnsafeURLError):
        assert_public_url("https://evil.example/", resolver=lambda _h: ["192.168.1.10"])


# ---------------------------------------------------------------- deterministic logic
def test_source_evaluation_factors():
    study = "Abstract. Our study surveyed 1,200 participants. Methodology: we measured output. " * 20
    primary = evaluate_source(domain="nature.com", url="https://nature.com/a", text=study, fetch_status="full",
                              published_date="2025-03-01", author="A. Researcher", same_domain_count=1, now_year=2026)
    weak = evaluate_source(domain="reddit.com", url="https://reddit.com/r/x", text="I think so", fetch_status="snippet",
                           published_date=None, author=None, same_domain_count=4, now_year=2026)
    assert primary["source_type"] == "primary" and primary["label"] == "high"
    assert weak["label"] == "low" and weak["score"] < primary["score"]
    assert "same domain" in weak["factors"]["independence"]["reason"]
    assert classify_source_type("en.wikipedia.org", "https://en.wikipedia.org/wiki/X", "text " * 200)[0] == "secondary"
    # A bare PDF on an unknown host is not automatically primary.
    assert classify_source_type("cdn.example.com", "https://cdn.example.com/a.pdf", "Some marketing brochure text. " * 30)[0] != "primary"
    # Rich content cannot lift an unknown publisher to "high".
    blog = evaluate_source(domain="someblog.com", url="https://someblog.com/p", text=study, fetch_status="full",
                           published_date="2026-01-01", author="Writer", same_domain_count=1, now_year=2026)
    assert blog["score"] >= 0.7 and blog["label"] == "medium"


def test_perspective_cleaning_removes_invented_citations():
    raw = PerspectiveAnalysis(
        technical={"summary": "Works well [1] [9].", "key_points": ["Fast [2]", "[9]"], "confidence": "high"},
        ethical={"summary": "Nothing cited.", "key_points": [], "confidence": "high"},
    )
    data = clean_perspectives(raw, {1, 2})
    assert "[9]" not in data["technical"]["summary"] and data["technical"]["key_points"] == ["Fast [2]"]
    assert data["technical"]["cited_sources"] == [1, 2]
    assert data["ethical"]["confidence"] == "low"  # no citations -> cannot claim confidence

    # Confidence is capped by real verification results, and uncited points are flagged.
    raw2 = PerspectiveAnalysis(technical={"summary": "Fast [1].", "key_points": ["Unsourced point"], "confidence": "high"})
    state = {
        "claims": [{"id": "c1_0", "source_id": 1}, {"id": "c1_1", "source_id": 1}],
        "verifications": {"c1_0": {"status": "supported", "supporting_sources": [1, 2]}, "c1_1": {"status": "unverified"}},
    }
    tech = clean_perspectives(raw2, {1, 2}, state)["technical"]
    assert tech["confidence"] == "medium" and "Lowered" in tech["confidence_note"]
    assert tech["key_points"] == ["Unsourced point (no source cited)"]


def test_compare_reports_detects_changes():
    base = {
        "claims_snapshot": [{"claim": "A grew 5%", "status": "unverified"}, {"claim": "B fell", "status": "supported"}],
        "references": [{"number": 1, "title": "One", "url": "https://a.com", "domain": "a.com"}],
        "contradictions": [], "conclusion": "Old conclusion.", "research_gaps": ["gap 1"],
    }
    target = {
        "claims_snapshot": [{"claim": "A grew 5%.", "status": "supported"}, {"claim": "C rose", "status": "contradicted"}],
        "references": [{"number": 1, "title": "One", "url": "https://a.com", "domain": "a.com"},
                       {"number": 2, "title": "Two", "url": "https://b.com", "domain": "b.com"}],
        "contradictions": [{"topic": "C", "description": "d"}], "conclusion": "New conclusion.", "research_gaps": [],
    }
    d = compare_reports(base, target)
    assert d["summary"] == {"claims_added": 1, "claims_removed": 1, "status_changes": 1, "sources_added": 1,
                            "sources_removed": 0, "new_contradictions": 1, "conclusion_changed": True}
    assert d["claims"]["status_changed"][0]["from"] == "unverified"
    assert compare_reports({}, target)["claims_available"] is False


def test_migration_upgrades_v1_database_without_losing_data(tmp_path):
    """A database created by v1 (create_all, no Alembic history) is stamped and upgraded in place."""
    from alembic import command
    from alembic.config import Config

    from app.database.session import migrate

    url = f"sqlite:///{tmp_path / 'v1.db'}"
    engine = create_engine(url)
    root = Path(__file__).resolve().parents[1]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.attributes["skip_logging"] = True
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001")  # exactly the v1 schema
        conn.execute(text("DROP TABLE alembic_version"))  # v1 never had Alembic
        conn.execute(text(
            "INSERT INTO users (email, full_name, hashed_password, is_active, created_at, updated_at) "
            "VALUES ('old@example.com', 'Old', 'x', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ))

    migrate(engine)

    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0003"
        assert conn.execute(text("SELECT email FROM users")).scalar() == "old@example.com"
        # The v1 user is kept and simply starts as "not verified".
        assert conn.execute(text("SELECT email_verified FROM users")).scalar() in (0, False)
    columns = {c["name"] for c in inspect(engine).get_columns("research_projects")}
    assert {"perspectives", "follow_up_round", "follow_up", "share_token", "include_academic", "refresh_interval_days"} <= columns
    assert {"documents", "report_questions"} <= set(inspect(engine).get_table_names())
    migrate(engine)  # running again is a no-op


def test_clean_title_strips_markup():
    from app.tools.sanitize import clean_title

    assert clean_title("I. <u>NEW 2023 EFFICIENCY REGULATIONS</u>") == "I. NEW 2023 EFFICIENCY REGULATIONS"
    assert clean_title("Heat &amp; Power <b>Guide</b>\n") == "Heat & Power Guide"
    assert clean_title("Plain title") == "Plain title"
