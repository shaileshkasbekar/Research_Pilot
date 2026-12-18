"""Tests for the ResearchPilot 2.1 features: token usage tracking, in-call cancellation,
shareable report links, academic sources, uploaded documents, report Q&A,
scheduled refresh, password reset and email verification."""
from app.llm.client import add_usage, check_run_cancelled, record_usage, usage_scope
from tests.test_v2 import client, completed_project, register  # noqa: F401  (client is a fixture)

import pytest

from app.graph.deps import RunCancelled


# ---------------------------------------------------------------- token usage
def test_usage_scope_counts_tokens_and_cancels():
    with usage_scope() as usage:
        record_usage("m1", {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
        record_usage("m2", {"input_tokens": 1, "output_tokens": 1})
    assert usage["calls"] == 2 and usage["total_tokens"] == 17
    assert usage["by_model"]["m1"] == {"calls": 1, "total_tokens": 15}
    # Outside a scope nothing is recorded and nothing fails.
    record_usage("m1", {"total_tokens": 99})
    assert add_usage(usage, usage)["total_tokens"] == 34

    with usage_scope(cancel_check=lambda: True):
        with pytest.raises(RunCancelled):
            check_run_cancelled()


def test_research_run_records_token_usage(client):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    usage = detail["metrics"]["llm_usage"]
    # The fake LLM reports 120 tokens per call, through LangGraph's worker threads.
    assert usage["calls"] > 3 and usage["total_tokens"] == usage["calls"] * 120
    assert set(usage["by_model"]) <= {"fake-fast", "fake-main"}

    first_total = usage["total_tokens"]
    r = client.post(f"/api/research/{pid}/follow-up", json={"questions": ["What limits rooftop solar adoption?"]}, headers=headers)
    assert r.status_code == 202, r.text
    metrics = client.get(f"/api/research/{pid}", headers=headers).json()["metrics"]
    assert metrics["llm_usage"]["total_tokens"] > first_total  # follow-up rounds add up
    assert metrics["follow_up_rounds"][-1]["llm_usage"]["total_tokens"] == metrics["llm_usage"]["total_tokens"] - first_total

    tokens = client.get("/api/stats/usage", headers=headers).json()["tokens"]
    assert tokens["runs_with_usage"] == 1
    assert tokens["total_tokens"] == metrics["llm_usage"]["total_tokens"]
    assert tokens["last_30_days"] == tokens["total_tokens"]
    assert sum(d["tokens"] for d in tokens["daily"]) == tokens["total_tokens"]


# ---------------------------------------------------------------- helpers
import io  # noqa: E402
from datetime import timedelta  # noqa: E402

from app.routes import reports as report_routes  # noqa: E402
from app.services import email_service, scheduler, task_runner  # noqa: E402
from app.services.research_runner import run_research  # noqa: E402
from tests.fakes import FakeLLM  # noqa: E402

DOC_TEXT = (
    "Internal field notes on rooftop solar installations. Our team installed 140 systems in 2024. "
    "Average installation time dropped from five days to three days after switching suppliers. "
    "Customers most often asked about battery storage and grid export tariffs. "
) * 3


def upload(client, headers, name="notes.txt", data=DOC_TEXT.encode()):
    return client.post("/api/documents", files={"file": (name, data, "application/octet-stream")}, headers=headers)


def make_pdf() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for sentence in DOC_TEXT.split(". "):
        c.drawString(40, y, sentence[:90])
        y -= 16
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- sharing
def test_share_link_gives_read_only_public_report(client):
    headers, email, _ = register(client)
    other, _, _ = register(client)
    pid = completed_project(client, headers)

    assert client.post(f"/api/research/{pid}/share", headers=other).status_code == 404
    share = client.post(f"/api/research/{pid}/share", headers=headers).json()
    assert share["path"] == f"/shared/{share['token']}" and share["url"].endswith(share["path"])
    assert client.post(f"/api/research/{pid}/share", headers=headers).json()["token"] == share["token"]  # stable
    assert client.get(f"/api/research/{pid}", headers=headers).json()["shared"] is True

    public = client.get(f"/api/public/reports/{share['token']}")  # no login
    assert public.status_code == 200
    body = public.json()
    assert body["title"] and body["content"]["executive_summary"] and body["version"] == 1
    assert email not in public.text and "owner" not in body
    pdf = client.get(f"/api/public/reports/{share['token']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    assert client.delete(f"/api/research/{pid}/share", headers=headers).status_code == 204
    assert client.get(f"/api/public/reports/{share['token']}").status_code == 404
    assert client.get("/api/public/reports/not-a-real-token-at-all").status_code == 404


# ---------------------------------------------------------------- ask the report
def test_ask_report_answers_with_valid_citations_only(client, fake_deps):
    client.app.dependency_overrides[report_routes.qa_services] = lambda: (FakeLLM(), fake_deps.vector_store)
    try:
        headers, _, _ = register(client)
        other, _, _ = register(client)
        pid = completed_project(client, headers)
        before = client.get(f"/api/research/{pid}", headers=headers).json()["metrics"]["llm_usage"]["total_tokens"]

        r = client.post(f"/api/research/{pid}/ask", json={"question": "How fast did solar capacity grow in 2023?"}, headers=headers)
        assert r.status_code == 201, r.text
        answer = r.json()["answer"]
        numbers = [c["number"] for c in answer["citations"]]
        assert numbers and 99 not in numbers and "[99]" not in answer["answer"]
        assert all(c["url"] for c in answer["citations"]) and answer["insufficient"] is False
        assert r.json()["report_version"] == 1

        listed = client.get(f"/api/research/{pid}/questions", headers=headers).json()
        assert len(listed) == 1 and listed[0]["question"].startswith("How fast")
        after = client.get(f"/api/research/{pid}", headers=headers).json()["metrics"]["llm_usage"]["total_tokens"]
        assert after == before + 120  # the question's tokens count towards the project

        assert client.post(f"/api/research/{pid}/ask", json={"question": "Who?"}, headers=headers).status_code == 422
        assert client.post(f"/api/research/{pid}/ask", json={"question": "Is this visible?"}, headers=other).status_code == 404
    finally:
        client.app.dependency_overrides.pop(report_routes.qa_services, None)


# ---------------------------------------------------------------- academic sources
def test_academic_papers_are_added_only_when_requested(client, fake_deps):
    headers, _, _ = register(client)
    pid = completed_project(client, headers)
    assert fake_deps.academic.queries == []
    plain = client.get(f"/api/research/{pid}", headers=headers).json()["sources"]
    assert not any("arxiv.org" in s["url"] for s in plain)

    r = client.post("/api/research", json={"topic": "Growth of solar energy", "depth": "quick", "include_academic": True}, headers=headers)
    assert r.status_code == 202 and r.json()["status"] == "completed", r.text
    assert r.json()["include_academic"] is True and fake_deps.academic.queries
    sources = client.get(f"/api/research/{r.json()['id']}", headers=headers).json()["sources"]
    papers = [s for s in sources if s["domain"] == "arxiv.org"]
    assert papers and papers[0]["author"].startswith("A. Researcher") and papers[0]["fetch_status"] == "full"
    assert papers[0]["credibility_label"] in ("high", "medium")


# ---------------------------------------------------------------- uploaded documents
def test_uploaded_documents_become_sources(client):
    headers, _, _ = register(client)
    other, _, _ = register(client)

    txt = upload(client, headers)
    assert txt.status_code == 201, txt.text
    pdf = upload(client, headers, "report.pdf", make_pdf())
    assert pdf.status_code == 201, pdf.text
    assert pdf.json()["pages"] == 1
    assert upload(client, headers, "fake.pdf", b"MZ\x90\x00 not really a pdf" * 20).status_code == 422
    assert upload(client, headers, "virus.exe", b"x" * 500).status_code == 422
    assert upload(client, headers, "short.txt", b"too short").status_code == 422
    assert len(client.get("/api/documents", params={"unused": True}, headers=headers).json()) == 2

    ids = [txt.json()["id"], pdf.json()["id"]]
    assert client.post("/api/research", json={"topic": "Rooftop solar operations", "document_ids": ids}, headers=other).status_code == 404
    r = client.post("/api/research", json={"topic": "Rooftop solar operations", "depth": "quick", "document_ids": ids}, headers=headers)
    assert r.status_code == 202 and r.json()["status"] == "completed", r.text
    pid = r.json()["id"]

    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert [d["id"] for d in detail["documents"]] == ids
    sources = client.get(f"/api/research/{pid}", headers=headers).json()["sources"]
    uploaded = [s for s in sources if s["url"].startswith("document://")]
    assert len(uploaded) == 2 and all(s["source_type"] == "uploaded" for s in uploaded)
    assert uploaded[0]["citation_number"] == 1 and uploaded[0]["title"] == "notes.txt"

    # A document belongs to one project: it cannot be reused or deleted while attached.
    assert client.post("/api/research", json={"topic": "Rooftop solar again", "document_ids": ids[:1]}, headers=headers).status_code == 409
    assert client.delete(f"/api/documents/{ids[0]}", headers=headers).status_code == 409
    assert client.get("/api/documents", params={"unused": True}, headers=headers).json() == []
    spare = upload(client, headers).json()["id"]
    assert client.delete(f"/api/documents/{spare}", headers=other).status_code == 404
    assert client.delete(f"/api/documents/{spare}", headers=headers).status_code == 204


# ---------------------------------------------------------------- scheduled refresh
def test_scheduled_refresh_runs_a_new_round(client, monkeypatch, fake_deps):
    monkeypatch.setattr(task_runner, "submit_research", run_research)
    headers, _, _ = register(client)
    pid = completed_project(client, headers)

    r = client.put(f"/api/research/{pid}/schedule", json={"interval_days": 7}, headers=headers)
    assert r.status_code == 200 and r.json()["refresh_interval_days"] == 7 and r.json()["next_refresh_at"]
    assert client.put(f"/api/research/{pid}/schedule", json={"interval_days": 400}, headers=headers).status_code == 422

    assert scheduler.run_due_refreshes() == []  # not due yet
    searched_before = len(fake_deps.search.queries)
    started = scheduler.run_due_refreshes(now=scheduler.utcnow_naive() + timedelta(days=8))
    assert started == [pid]
    assert any("latest" in q for q in fake_deps.search.queries[searched_before:])

    detail = client.get(f"/api/research/{pid}", headers=headers).json()
    assert detail["status"] == "completed" and detail["refresh_count"] == 1
    assert detail["metrics"]["follow_up_rounds"][-1]["kind"] == "refresh"
    versions = client.get(f"/api/research/{pid}/reports", headers=headers).json()
    assert len(versions) == 2 and versions[0]["origin"] == "refresh"
    latest = client.get(f"/api/research/{pid}/report", headers=headers).json()
    assert latest["content"]["changes"]["kind"] == "refresh" and latest["changes"] is not None
    # A refresh does not use up the user's own follow-up allowance.
    r = client.post(f"/api/research/{pid}/follow-up", json={"questions": ["What limits rooftop solar adoption?"]}, headers=headers)
    assert r.status_code == 202, r.text

    off = client.put(f"/api/research/{pid}/schedule", json={"interval_days": None}, headers=headers).json()
    assert off["refresh_interval_days"] is None and off["next_refresh_at"] is None


# ---------------------------------------------------------------- password reset & email verification
def test_forgot_and_reset_password(client):
    headers, email, _ = register(client)
    email_service.sent_messages.clear()
    assert client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 202
    assert email_service.sent_messages == []  # same answer, but nothing is sent

    assert client.post("/api/auth/forgot-password", json={"email": email.upper()}).status_code == 202
    message = email_service.sent_messages[-1]
    assert message["to"] == email and "/reset-password?token=" in message["link"]
    token = message["link"].split("token=")[1]

    assert client.post("/api/auth/reset-password", json={"token": "x" * 40, "new_password": "brandnew123"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "brandnew123"}).status_code == 204
    assert client.post("/api/auth/login", json={"email": email, "password": "brandnew123"}).status_code == 200
    # Single use: the token was bound to the old password hash.
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "another1234"}).status_code == 400


def test_email_verification(client):
    email_service.sent_messages.clear()
    headers, email, _ = register(client)
    assert client.get("/api/auth/me", headers=headers).json()["email_verified"] is False
    message = email_service.sent_messages[-1]
    assert message["to"] == email and "/verify-email?token=" in message["link"]
    token = message["link"].split("token=")[1]

    # A verification token is not a login token, and a login token is not a verification token.
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    access = headers["Authorization"].split()[1]
    assert client.post("/api/auth/verify-email", json={"token": access}).status_code == 400

    r = client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json()["email_verified"] is True
    assert client.post("/api/auth/verify-email/send", headers=headers).json()["detail"].startswith("Your email is already")
