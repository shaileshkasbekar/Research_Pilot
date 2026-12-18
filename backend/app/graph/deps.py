"""Dependencies injected into graph nodes.

Agents never create their own LLM/search/vector-store clients. They receive them
here, which makes every agent testable with fakes (see tests/fakes.py).
"""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class RunCancelled(Exception):
    """The user cancelled the run; raised inside long nodes so they stop promptly."""


@dataclass
class GraphDeps:
    llm: Any  # LLMService-like: .structured(system, user, schema, fast=..., max_tokens=...)
    search: Any  # WebSearchTool-like: .search(query, max_results)
    fetcher: Any  # PageFetcher-like: .fetch(url) -> FetchedPage
    vector_store: Any  # VectorStore-like: .add_source(), .query()
    is_cancelled: Callable[[int], bool] | None = None  # project_id -> cancelled?
    academic: Any = None  # AcademicSearchTool-like: .search(query) -> list[Paper]; used when the run asks for it

    def check_cancelled(self, state: dict) -> None:
        """Called between expensive steps inside a node (each fetch, each LLM batch)."""
        if self.is_cancelled is not None and state.get("project_id") is not None and self.is_cancelled(state["project_id"]):
            raise RunCancelled()
