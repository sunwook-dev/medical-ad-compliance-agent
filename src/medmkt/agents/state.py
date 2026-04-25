"""Agent state definition for LangGraph compliance checker."""

from __future__ import annotations

from typing import Any, TypedDict

from medmkt.schemas.regulation import ViolationFinding


class AgentState(TypedDict, total=False):
    """State dict for compliance agent graph.

    total=False allows partial updates: nodes only return keys they produce.
    """

    ad_copy: str
    product_category: str
    retrieved_nodes: list[dict[str, Any]]
    retrieval_query: str
    is_violation: bool
    violations: list[ViolationFinding]
    rewritten_copy: str | None
    rewrite_attempts: int
    self_critic_is_violation: bool
    self_critic_violations: list[ViolationFinding]
    report: dict[str, Any]
    error: str | None
    model_used: str
