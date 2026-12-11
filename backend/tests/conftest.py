import os
import sys
import tempfile
from pathlib import Path

# Configure an isolated test environment BEFORE the app is imported.
_tmp = tempfile.mkdtemp(prefix="researchpilot-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["CHROMA_PATH"] = str(Path(_tmp) / "chroma")
os.environ["ENVIRONMENT"] = "test"
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["TASK_BACKEND"] = "thread"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256-signing"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from app.graph.builder import build_graph  # noqa: E402
from app.graph.deps import GraphDeps  # noqa: E402
from tests.fakes import FakeFetcher, FakeLLM, FakeSearch, FakeVectorStore  # noqa: E402


@pytest.fixture
def fake_deps() -> GraphDeps:
    return GraphDeps(llm=FakeLLM(), search=FakeSearch(), fetcher=FakeFetcher(), vector_store=FakeVectorStore())


@pytest.fixture
def fake_graph(fake_deps):
    return build_graph(fake_deps)
