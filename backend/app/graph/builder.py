"""Builds the LangGraph workflow that coordinates the agents.

            START
              │ (route_start)
      ┌───────┴────────┐
   planner             │ (resume after approval)
      │ (route_after_plan)
      ├─ await_approval → END (paused for human review)
      ▼
   research ◄──────────────┬───────────────┐
      ▼                    │               │
   extract                 │               │
      │ (sufficiency)      │               │
      ├─ refine ─► refine_queries          │
      ▼                                    │
   verify                                  │
      │ (route_after_verify)               │
      ├─ gap_search ───────────────────────┘
      ▼
   analyze ─► perspectives ─► write_report ─► validate_citations
                   ▲                 │ (route_after_validation)
                   └──── rewrite ────┤
                                     ▼
                                    END

Design notes:
- 7 agents map to 10 nodes. Cheap deterministic steps (gap search, citation validation)
  are plain functions, not LLM agents.
- Nodes are pure: they read state and return a partial update. Persistence to the
  database happens outside the graph (services/research_runner.py), which keeps
  agents testable and the graph reusable.
"""
import logging
import time

from langgraph.graph import END, START, StateGraph

from app.agents.analyst import analyze_node
from app.agents.citation_validator import validate_citations_node
from app.agents.extractor import extract_node
from app.agents.perspectives import perspectives_node
from app.agents.planner import planner_node
from app.agents.reporter import write_report_node
from app.agents.researcher import gap_search_node, refine_queries_node, research_node
from app.agents.verifier import verify_node
from app.graph.deps import GraphDeps, RunCancelled
from app.graph.routing import (
    route_after_extract,
    route_after_plan,
    route_after_validation,
    route_after_verify,
    route_start,
)
from app.graph.state import ResearchState, log

logger = logging.getLogger(__name__)


class NodeError(Exception):
    """A critical step failed; the research run cannot continue."""


def _wrap(name: str, fn, deps: GraphDeps, critical: bool):
    """Add timing, logging and error policy around a node.

    critical=True  -> failure stops the run with a clear error.
    critical=False -> failure is logged and the workflow continues with available data.
    """

    def node(state: ResearchState) -> dict:
        started = time.perf_counter()
        try:
            update = fn(state, deps) or {}
        except RunCancelled:
            raise  # never swallowed, even by non-critical nodes
        except Exception as exc:  # noqa: BLE001
            logger.exception("Node %s failed", name)
            if critical:
                raise NodeError(f"{name} failed: {exc}") from exc
            return {
                "errors": [f"{name}: {exc}"],
                "logs": [log(name, f"Step failed ({exc}); continuing with available data", "error")],
            }
        elapsed = round(time.perf_counter() - started, 2)
        update["logs"] = list(update.get("logs") or []) + [log(name, f"Step finished in {elapsed}s", "debug", seconds=elapsed)]
        return update

    return node


def build_graph(deps: GraphDeps):
    g = StateGraph(ResearchState)
    nodes = {
        "planner": (planner_node, True),
        "research": (research_node, True),
        "extract": (extract_node, False),
        "refine_queries": (refine_queries_node, False),
        "verify": (verify_node, False),
        "gap_search": (gap_search_node, False),
        "analyze": (analyze_node, False),
        "perspectives": (perspectives_node, False),
        "write_report": (write_report_node, True),
        "validate_citations": (validate_citations_node, True),
    }
    for name, (fn, critical) in nodes.items():
        g.add_node(name, _wrap(name, fn, deps, critical))

    g.add_conditional_edges(START, route_start, {"planner": "planner", "research": "research"})
    g.add_conditional_edges("planner", route_after_plan, {"await_approval": END, "research": "research"})
    g.add_edge("research", "extract")
    g.add_conditional_edges("extract", route_after_extract, {"verify": "verify", "refine": "refine_queries"})
    g.add_edge("refine_queries", "research")
    g.add_conditional_edges("verify", route_after_verify, {"gap_search": "gap_search", "analyze": "analyze"})
    g.add_edge("gap_search", "research")
    g.add_edge("analyze", "perspectives")
    g.add_edge("perspectives", "write_report")
    g.add_edge("write_report", "validate_citations")
    g.add_conditional_edges("validate_citations", route_after_validation, {"done": END, "rewrite": "write_report"})
    return g.compile()


_graph = None


def get_graph():
    """Graph wired with the real services (built lazily, reused across runs)."""
    global _graph
    if _graph is None:
        from app.llm.client import LLMService
        from app.services.cancellation import is_cancelled
        from app.rag.vector_store import VectorStore
        from app.tools.fetcher import PageFetcher
        from app.tools.academic import AcademicSearchTool
        from app.tools.search import WebSearchTool

        _graph = build_graph(
            GraphDeps(
                llm=LLMService(),
                search=WebSearchTool(),
                fetcher=PageFetcher(),
                vector_store=VectorStore(),
                is_cancelled=is_cancelled,
                academic=AcademicSearchTool(),
            )
        )
    return _graph

