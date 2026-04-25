"""Node functions and protocols for compliance agent graph."""

from __future__ import annotations

import json
from typing import Any, Callable, Protocol, runtime_checkable

from pydantic import BaseModel

from medmkt.agents.prompts import (
    CLASSIFICATION_SYSTEM,
    CLASSIFICATION_USER,
    REVISION_SYSTEM,
    REVISION_USER,
    VIOLATION_ANALYSIS_SYSTEM,
    VIOLATION_ANALYSIS_USER,
    format_law_context,
    format_violations_summary,
)
from medmkt.agents.state import AgentState
from medmkt.schemas.regulation import ViolationFinding

_MAX_REWRITES = 3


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


class ClassificationResult(BaseModel):
    """Structured output from category classification LLM call."""

    product_category: str
    confidence: str
    reasoning: str


class AnalysisResult(BaseModel):
    """Structured output from violation analysis LLM call."""

    is_violation: bool
    overall_verdict: str
    violations: list[ViolationFinding]


def make_classify_node(llm: LLMClient) -> Callable[[AgentState], dict]:
    """Factory: create category classifier node.

    Skips classification if product_category is already set to a known value.
    """

    _known_categories = {"medical", "medical_device", "cosmetic", "health_food"}

    def classify(state: AgentState) -> dict:
        """Auto-classify product category from ad copy."""
        existing = state.get("product_category", "unknown")
        if existing in _known_categories:
            return {}

        ad_copy = state.get("ad_copy", "")
        if not ad_copy:
            return {"product_category": "unknown"}

        messages = [
            {"role": "system", "content": CLASSIFICATION_SYSTEM},
            {"role": "user", "content": CLASSIFICATION_USER.format(ad_copy=ad_copy)},
        ]

        try:
            response = llm.invoke(messages)
            raw = response.content.strip() if hasattr(response, "content") else str(response).strip()

            # Strip markdown code fences if present
            if "```json" in raw:
                raw = raw.split("```json", 1)[1].split("```", 1)[0]
            elif "```" in raw:
                raw = raw.split("```", 1)[1].split("```", 1)[0]

            data = json.loads(raw.strip())
            category = data.get("product_category", "unknown")

            if category not in _known_categories:
                category = "unknown"

            return {"product_category": category}
        except Exception as e:
            return {"product_category": "unknown", "error": f"분류 실패: {e}"}

    return classify


def make_retrieve_node(retriever: RetrieverProtocol) -> Callable[[AgentState], dict]:
    """Factory: create retrieve node with injected retriever."""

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
    """Factory: create analyze node with injected LLM."""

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

    On retry (self_critic_is_violation=True), rewrites the previous rewritten_copy
    using self_critic_violations instead of the original violations.
    """

    def rewrite(state: AgentState) -> dict:
        """Generate revised ad copy based on violations."""
        is_retry = state.get("self_critic_is_violation", False) and state.get("rewritten_copy")
        current_copy = state["rewritten_copy"] if is_retry else state.get("ad_copy", "")
        current_violations = state.get("self_critic_violations") or state.get("violations", [])
        attempts = state.get("rewrite_attempts", 0) + 1

        violations_summary = format_violations_summary(current_violations)

        messages = [
            {"role": "system", "content": REVISION_SYSTEM},
            {
                "role": "user",
                "content": REVISION_USER.format(
                    ad_copy=current_copy,
                    violations_summary=violations_summary,
                ),
            },
        ]

        try:
            response = llm.invoke(messages)
            rewritten = response.content.strip() if hasattr(response, "content") else str(response).strip()
            return {"rewritten_copy": rewritten, "rewrite_attempts": attempts}
        except Exception as e:
            return {"error": f"재작성 실패: {e}"}

    return rewrite


def make_self_critic_node(llm: LLMClient) -> Callable[[AgentState], dict]:
    """Factory: create self-critic node that re-analyzes rewritten copy.

    Re-runs the violation detector on rewritten_copy using the already-retrieved
    law nodes, without an extra retrieval step.
    """

    def self_critic(state: AgentState) -> dict:
        """Re-analyze rewritten copy to verify compliance."""
        if state.get("error"):
            return {}

        rewritten = state.get("rewritten_copy", "")
        nodes = state.get("retrieved_nodes", [])

        if not rewritten:
            return {"self_critic_is_violation": False, "self_critic_violations": []}

        law_context = format_law_context(nodes)
        structured_llm = llm.with_structured_output(AnalysisResult)

        messages = [
            {"role": "system", "content": VIOLATION_ANALYSIS_SYSTEM},
            {
                "role": "user",
                "content": VIOLATION_ANALYSIS_USER.format(
                    ad_copy=rewritten,
                    num_articles=len(nodes),
                    law_context=law_context,
                ),
            },
        ]

        try:
            result: AnalysisResult = structured_llm.invoke(messages)
            return {
                "self_critic_is_violation": result.is_violation,
                "self_critic_violations": result.violations,
            }
        except Exception as e:
            return {"error": f"자가 검증 실패: {e}"}

    return self_critic


def build_report(state: AgentState) -> dict:
    """Pure function: assemble ViolationReport from state."""
    from medmkt.schemas.regulation import ViolationReport

    ad_copy = state.get("ad_copy", "")
    violations = state.get("violations", [])
    is_violation = state.get("is_violation", False)
    rewritten = state.get("rewritten_copy")
    model_used = state.get("model_used", "unknown")
    rewrite_attempts = state.get("rewrite_attempts")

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
        rewrite_attempts=rewrite_attempts,
    )

    return {"report": report.model_dump()}


def should_rewrite(state: AgentState) -> str:
    """Pure routing function: decide if rewriting is needed."""
    if state.get("error"):
        return "build_report"

    return "rewrite" if state.get("is_violation", False) else "build_report"


def should_retry_rewrite(state: AgentState) -> str:
    """Pure routing function: decide if self-critic loop should retry rewrite.

    Returns 'rewrite' if rewritten copy still violates AND under max attempts.
    Returns 'build_report' otherwise (pass or max retries exhausted).
    """
    if state.get("error"):
        return "build_report"

    attempts = state.get("rewrite_attempts", 0)
    if state.get("self_critic_is_violation") and attempts < _MAX_REWRITES:
        return "rewrite"
    return "build_report"
