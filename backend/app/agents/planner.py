"""Agent 1 – Research Planner: topic -> objective, research questions, search queries."""
from pydantic import BaseModel, Field

from app.agents.prompts import PLANNER_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.depth import get_depth
from app.graph.state import ResearchState, log
from app.tools.sanitize import clean_text


class PlannedQuestion(BaseModel):
    question: str = Field(min_length=5, max_length=400)
    search_queries: list[str] = Field(min_length=1, max_length=4)


class ResearchPlan(BaseModel):
    objective: str = Field(min_length=5, max_length=800)
    research_type: str = Field(default="general", max_length=40)
    scope: str = Field(default="", max_length=800)
    sections: list[str] = Field(default_factory=list, max_length=12)
    questions: list[PlannedQuestion] = Field(min_length=1, max_length=10)


def unique_queries(questions: list[dict]) -> list[str]:
    seen, out = set(), []
    for q in questions:
        for query in q["search_queries"]:
            key = query.lower().strip()
            if key and key not in seen:
                seen.add(key)
                out.append(query.strip())
    return out


def planner_node(state: ResearchState, deps: GraphDeps) -> dict:
    cfg = get_depth(state.get("depth"))
    topic = clean_text(state["topic"], 1000)
    plan: ResearchPlan = deps.llm.structured(
        PLANNER_SYSTEM.format(num_questions=cfg.num_questions, queries_per_question=cfg.queries_per_question),
        f"Research topic:\n{topic}",
        ResearchPlan,
        max_tokens=1500,
    )
    questions = [
        {
            "index": i,
            "question": clean_text(q.question, 400),
            "search_queries": [clean_text(s, 150) for s in q.search_queries[: cfg.queries_per_question]],
        }
        for i, q in enumerate(plan.questions[: cfg.num_questions])
    ]
    return {
        "plan": {
            "objective": plan.objective,
            "research_type": plan.research_type,
            "scope": plan.scope,
            "sections": plan.sections,
        },
        "questions": questions,
        "pending_queries": unique_queries(questions),
        "logs": [log("planner", f"Created a research plan with {len(questions)} questions", objective=plan.objective)],
    }
