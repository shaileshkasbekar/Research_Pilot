"""Research depth presets: how much work each depth level does.

The limits keep runs inside Groq's free-tier token budgets and bound every loop
in the graph so a run always terminates.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class DepthConfig:
    num_questions: int
    queries_per_question: int
    results_per_query: int
    max_sources: int
    claims_per_source: int
    max_iterations: int  # max search rounds (initial + refinements)
    min_sources: int  # evidence-sufficiency thresholds
    min_claims: int
    max_verify_claims: int  # claims checked per verification round
    verify_rounds: int  # extra "find more evidence" rounds after verification


DEPTH_CONFIGS: dict[str, DepthConfig] = {
    "quick": DepthConfig(3, 1, 4, 6, 4, 1, 3, 6, 12, 0),
    "detailed": DepthConfig(5, 2, 4, 12, 5, 2, 6, 15, 24, 1),
    "deep": DepthConfig(7, 2, 5, 20, 6, 3, 10, 30, 40, 1),
}


def max_sources(state: dict) -> int:
    """Source budget for this run: the depth preset, or a larger budget for follow-up rounds."""
    return state.get("source_budget") or get_depth(state.get("depth")).max_sources


def get_depth(depth: str | None) -> DepthConfig:
    return DEPTH_CONFIGS.get(depth or "quick", DEPTH_CONFIGS["quick"])
