"""Node functions and protocols for compliance agent graph."""

from __future__ import annotations

from typing import Any, Callable, Protocol, runtime_checkable

from pydantic import BaseModel

from medmkt.agents.prompts import (
    REVISION_SYSTEM,
    REVISION_USER,
    VIOLATION_ANALYSIS_SYSTEM,
    VIOLATION_ANALYSIS_USER,
    format_law_context,
    format_violations_summary,
)
from medmkt.agents.state import AgentState
from medmkt.schemas.regulation import Severity, ViolationFinding


@runtime_checkable
class RetrieverProtocol(Protocol):
    """Protocol for retriever interface (duck typing)."""

    def retrieve(
        self, query: str, top_k: int = 10, filters: dict[str, str] | None = None
    ) -> list[Any]:
        """Retrieve documents. Returns list of NodeWithScore."""


@runtime_checkable
class LLMClient(Protocol):
    """Protocol for LLM client interface (duck typing)."""

    def invoke(self, messages: list[dict[str, str]]) -> Any:
        """Invoke LLM with messages."""

    def with_structured_output(self, schema: type) -> LLMClient:
        """Return a new LLMClient with structured output enabled."""


class AnalysisResult(BaseModel):
    """Structured output from violation analysis LLM call."""

    is_violation: bool
    overall_verdict: str
    violations: list[ViolationFinding]


def make_retrieve_node(retriever: RetrieverProtocol) -> Callable[[AgentState], dict]:
    """Factory: create retrieve node with injected retriever.

    Args:
        retriever: Retriever instance (HybridRetriever, BM25Backend, or Mock).

    Returns:
        Node function for StateGraph.
    """

    def retrieve(state: AgentState) -> dict:
        """Retrieve regulations related to ad copy."""
        ad_copy = state.get("ad_copy", "")
        if not ad_copy:
            return {"error": "광고 문구가 없습니다"}

        try:
            nodes = retriever.retrieve(query=ad_copy, top_k=10, filters=None)
        except Exception as e:
            return {"error": f"검색 실패: {e}"}

        serialized = []
        for node in nodes:
            if hasattr(node, "node"):
                n = node.node
                score = getattr(node, "score", None)
            elif isinstance(node, tuple):
                n = node[0]
                score = node[1]
            else:
                continue

            serialized.append(
                {
                    "text": n.text,
                    "metadata": dict(n.metadata) if hasattr(n, "metadata") else {},
                    "score": score,
                }
            )

        return {
            "retrieved_nodes": serialized,
            "retrieval_query": ad_copy,
        }

    return retrieve


def make_analyze_node(llm: LLMClient) -> Callable[[AgentState], dict]:
    """Factory: create analyze node with injected LLM.

    Args:
        llm: LLM client (ChatOpenAI, ChatOllama, or Mock).

    Returns:
        Node function for StateGraph.
    """

    def analyze(state: AgentState) -> dict:
        """Analyze retrieved regulations for violations."""
        if state.get("error"):
            return {}

        ad_copy = state.get("ad_copy", "")
        nodes = state.get("retrieved_nodes", [])

        law_context = format_law_context(nodes)
        structured_llm = llm.with_structured_output(AnalysisResult)

        messages = [
            {"role": "system", "content": VIOLATION_ANALYSIS_SYSTEM},
            {
                "role": "user",
                "content": VIOLATION_ANALYSIS_USER.format(
                    ad_copy=ad_copy,
                    num_articles=len(nodes),
                    law_context=law_context,
                ),
            },
        ]

        try:
            result: AnalysisResult = structured_llm.invoke(messages)
            return {
                "is_violation": result.is_violation,
                "violations": result.violations,
                "model_used": getattr(llm, "model_name", "unknown"),
            }
        except Exception as e:
            return {"error": f"분석 실패: {e}"}

    return analyze


def make_rewrite_node(llm: LLMClient) -> Callable[[AgentState], dict]:
    """Factory: create rewrite node with injected LLM.

    Args:
        llm: LLM client for revision generation.

    Returns:
        Node function for StateGraph.
    """

    def rewrite(state: AgentState) -> dict:
        """Generate revised ad copy based on violations."""
        ad_copy = state.get("ad_copy", "")
        violations = state.get("violations", [])

        violations_summary = format_violations_summary(violations)

        messages = [
            {"role": "system", "content": REVISION_SYSTEM},
            {
                "role": "user",
                "content": REVISION_USER.format(
                    ad_copy=ad_copy,
                    violations_summary=violations_summary,
                ),
            },
        ]

        try:
            response = llm.invoke(messages)
            rewritten = response.content.strip() if hasattr(response, "content") else str(response).strip()
            return {"rewritten_copy": rewritten}
        except Exception as e:
            return {"error": f"재작성 실패: {e}"}

    return rewrite


def build_report(state: AgentState) -> dict:
    """Pure function: assemble ViolationReport from state.

    Args:
        state: Current agent state.

    Returns:
        Dict with 'report' key containing ViolationReport dict.
    """
    from medmkt.schemas.regulation import ProductCategory, ViolationReport

    ad_copy = state.get("ad_copy", "")
    violations = state.get("violations", [])
    is_violation = state.get("is_violation", False)
    rewritten = state.get("rewritten_copy")
    model_used = state.get("model_used", "unknown")

    overall_verdict = "fail" if is_violation else "pass"
    if violations and any(v.severity == "high" for v in violations):
        overall_verdict = "fail"
    elif violations:
        overall_verdict = "warn"

    report = ViolationReport(
        copy=ad_copy,
        product_category=state.get("product_category", "unknown"),
        findings=violations,
        overall_verdict=overall_verdict,
        rewritten_copy=rewritten,
        evaluated_with=model_used,
    )

    return {"report": report.model_dump()}


def should_rewrite(state: AgentState) -> str:
    """Pure routing function: decide if rewriting is needed.

    Args:
        state: Current agent state.

    Returns:
        "rewrite" if violations found, else "build_report".
    """
    if state.get("error"):
        return "build_report"

    return "rewrite" if state.get("is_violation", False) else "build_report"
