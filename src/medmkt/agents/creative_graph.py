"""StateGraph construction for the ad copy generation agent (W7)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, StateGraph

from medmkt.agents.creative_nodes import (
    CreativeState,
    build_creative_report,
    make_compliance_filter_node,
    make_generate_node,
)
from medmkt.agents.graph import _build_llm, _build_retriever
from medmkt.agents.nodes import LLMClient, RetrieverProtocol
from medmkt.config import get_settings


def build_creative_graph(
    retriever: RetrieverProtocol,
    llm: LLMClient,
) -> Any:
    """Assemble the copy generation StateGraph.

    Topology:
      generate → compliance_filter → build_creative_report → END

    Args:
        retriever: Used to fetch relevant regulations for compliance filtering.
        llm: LLM client for copy generation and compliance analysis.

    Returns:
        Compiled LangGraph.
    """
    graph = StateGraph(CreativeState)

    graph.add_node("generate", make_generate_node(llm))
    graph.add_node("compliance_filter", make_compliance_filter_node(retriever, llm))
    graph.add_node("build_creative_report", build_creative_report)

    graph.set_entry_point("generate")
    graph.add_edge("generate", "compliance_filter")
    graph.add_edge("compliance_filter", "build_creative_report")
    graph.add_edge("build_creative_report", END)

    return graph.compile()


@lru_cache(maxsize=1)
def get_compiled_creative_graph() -> Any:
    """Build creative graph with real LLM and retriever from settings."""
    s = get_settings()
    from medmkt.agents.graph import _setup_tracing
    _setup_tracing(s)
    retriever = _build_retriever(s)
    llm = _build_llm(s)
    return build_creative_graph(retriever=retriever, llm=llm)
