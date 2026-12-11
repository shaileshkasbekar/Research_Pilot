"""Dependencies injected into graph nodes.

Agents never create their own LLM/search/vector-store clients. They receive them
here, which makes every agent testable with fakes (see tests/fakes.py).
"""
from dataclasses import dataclass
from typing import Any


@dataclass
class GraphDeps:
    llm: Any  # LLMService-like: .structured(system, user, schema, fast=..., max_tokens=...)
    search: Any  # WebSearchTool-like: .search(query, max_results)
    fetcher: Any  # PageFetcher-like: .fetch(url) -> FetchedPage
    vector_store: Any  # VectorStore-like: .add_source(), .query()
