"""Bounded, read-only tool execution for repository questions."""
import asyncio
from dataclasses import dataclass, field

from app.core.config import RETRIEVAL_TOP_K
from app.services.hybrid_retrieval import bm25_rank, hybrid_retrieve
from app.services.vector_store import list_chunks_by_paths
from app.services.workflow_router import route_workflow


@dataclass
class AgentState:
    repo_id: str
    question: str
    workflow: str
    instructions: str
    plan: list[str]
    evidence: list[dict] = field(default_factory=list)
    steps: list[dict[str, str]] = field(default_factory=list)

    def record(self, tool: str, status: str):
        self.steps.append({"tool": tool, "status": status})


def inspect_related(repo_id: str, evidence: list[dict], question: str) -> list[dict]:
    """Find source chunks from directly connected modules."""
    present = {item["path"] for item in evidence}
    paths = sorted({path for item in evidence for path in item.get("related_paths", [])} - present)
    if not paths:
        return []
    chunks = list_chunks_by_paths(repo_id, paths)
    ranked = bm25_rank(question, chunks)
    seen = set()
    result = []
    for item in ranked + chunks:
        if item["path"] not in seen:
            result.append({
                **item,
                "score": float(item.get("bm25_score", 0.0)),
                "score_kind": "graph",
                "confidence": 0.4,
                "match_reasons": [f"Connected module referenced by evidence ({item['path']})"],
            })
            seen.add(item["path"])
        if len(result) == 2:
            break
    return result


async def gather_evidence(repo_id: str, question: str, history_hint: str = "") -> AgentState:
    workflow, instructions = route_workflow(question)
    needs_graph = workflow in {"architecture", "dependencies", "bug_review", "technical_debt", "pull_request", "change_impact"}
    plan = ["search"] + (["inspect_related"] if needs_graph else []) + ["verify_evidence"]
    state = AgentState(repo_id, question, workflow, instructions, plan)
    state.evidence = await asyncio.to_thread(hybrid_retrieve, repo_id, question, RETRIEVAL_TOP_K, None, history_hint)
    state.record("search", "found" if state.evidence else "empty")
    if needs_graph and state.evidence:
        related = await asyncio.to_thread(inspect_related, repo_id, state.evidence, question)
        state.evidence.extend(related)
        state.record("inspect_related", f"{len(related)} modules")
    if not state.evidence:
        # One bounded retry using the prior question when available.
        retry_query = history_hint or " ".join(question.split()[:8])
        if retry_query and retry_query != question:
            state.evidence = await asyncio.to_thread(hybrid_retrieve, repo_id, retry_query, RETRIEVAL_TOP_K)
            state.record("search_retry", "found" if state.evidence else "empty")
    state.record("verify_evidence", "available" if state.evidence else "insufficient")
    return state
