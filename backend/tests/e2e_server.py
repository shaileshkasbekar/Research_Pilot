"""API server for browser (Playwright) tests: the real app, with offline fakes.

The research graph uses the deterministic fakes from tests/fakes.py, so a research
run finishes in about a second without API keys or network access. A throwaway
SQLite database and vector store are created in a temp folder on every start.

Run:  python -m tests.e2e_server            (from the backend folder; port 8001)

Never use this for real work: it adds a test-only route that returns the last
email link, and its AI answers are canned.
"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="researchpilot-e2e-")
os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{Path(_tmp) / 'e2e.db'}",
        "CHROMA_PATH": str(Path(_tmp) / "chroma"),
        "ENVIRONMENT": "test",  # emails are kept in memory instead of being sent
        "GROQ_API_KEY": "e2e-not-used",
        "TAVILY_API_KEY": "e2e-not-used",
        "TASK_BACKEND": "thread",
        "JWT_SECRET": "e2e-secret-that-is-long-enough-for-hs256-signing",
        "AUTH_RATE_LIMIT_PER_MINUTE": "100000",
        "RESEARCH_RATE_LIMIT_PER_MINUTE": "100000",
        "PUBLIC_RATE_LIMIT_PER_MINUTE": "100000",
        "CORS_ORIGINS": "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
        "EVAL_RESULTS_DIR": str(Path(_tmp) / "eval-results"),
    }
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from app.graph import builder  # noqa: E402
from app.graph.deps import GraphDeps  # noqa: E402
from app.main import app  # noqa: E402
from app.routes import reports  # noqa: E402
from app.services import email_service  # noqa: E402
from tests.fakes import FakeAcademic, FakeFetcher, FakeLLM, FakeSearch, FakeVectorStore  # noqa: E402

deps = GraphDeps(
    llm=FakeLLM(), search=FakeSearch(), fetcher=FakeFetcher(), vector_store=FakeVectorStore(), academic=FakeAcademic()
)
builder._graph = builder.build_graph(deps)
app.dependency_overrides[reports.qa_services] = lambda: (FakeLLM(), deps.vector_store)


@app.get("/api/test/last-email", include_in_schema=False)
def last_email(to: str):
    for message in reversed(email_service.sent_messages):
        if message["to"] == to.lower():
            return message
    raise HTTPException(status_code=404, detail="No email for this address")


if __name__ == "__main__":
    port = int(os.environ.get("E2E_API_PORT", "8001"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
