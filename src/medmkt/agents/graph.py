"""StateGraph construction for compliance agent."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from langgraph.graph import END, StateGraph

from medmkt.agents.nodes import (
    LLMClient,
    RetrieverProtocol,
    build_report,
    make_analyze_node,
    make_classify_node,
    make_retrieve_node,
    make_rewrite_node,
    make_self_critic_node,
    should_retry_rewrite,
    should_rewrite,
)
from medmkt.agents.state import AgentState
from medmkt.config import get_settings

_ANTHROPIC_DEFAULT_MODEL = "claude-haiku-4-5-20251001"


def build_graph(
    retriever: RetrieverProtocol,
    llm: LLMClient,
) -> Any:
    """Assemble StateGraph with injected dependencies.

    Graph topology (W8 — full workflow):
      classify → retrieve → analyze →(violation?)→ rewrite → self_critic
                                   ↘ build_report ←───────────────────────
      self_critic →(still violating & under limit?)→ rewrite
                ↘ build_report

    Args:
        retriever: Retriever instance (HybridRetriever, BM25Backend, or Mock).
        llm: LLM client (ChatOpenAI, ChatOllama, or Mock).

    Returns:
        Compiled LangGraph.
    """
    graph = StateGraph(AgentState)

    graph.add_node("classify", make_classify_node(llm))
    graph.add_node("retrieve", make_retrieve_node(retriever))
    graph.add_node("analyze", make_analyze_node(llm))
    graph.add_node("rewrite", make_rewrite_node(llm))
    graph.add_node("self_critic", make_self_critic_node(llm))
    graph.add_node("build_report", build_report)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "retrieve")
    graph.add_edge("retrieve", "analyze")
    graph.add_conditional_edges(
        "analyze",
        should_rewrite,
        {
            "rewrite": "rewrite",
            "build_report": "build_report",
        },
    )
    graph.add_edge("rewrite", "self_critic")
    graph.add_conditional_edges(
        "self_critic",
        should_retry_rewrite,
        {
            "rewrite": "rewrite",
            "build_report": "build_report",
        },
    )
    graph.add_edge("build_report", END)

    return graph.compile()


@lru_cache(maxsize=1)
def get_compiled_graph() -> Any:
    """Build graph with real LLM and retriever from settings.

    Returns:
        Compiled LangGraph ready for invoke/stream.
    """
    s = get_settings()
    _setup_tracing(s)
    retriever = _build_retriever(s)
    llm = _build_llm(s)
    return build_graph(retriever=retriever, llm=llm)


def _setup_tracing(settings: Any) -> None:
    """Configure LangSmith tracing from settings if enabled."""
    if settings.langsmith_api_key and settings.langsmith_tracing:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project


class _EmptyRetriever:
    """Fallback retriever when no law data is available. Returns empty results."""

    def retrieve(self, query: str, top_k: int = 10, filters: Any = None) -> list:
        return []


def _build_retriever(settings: Any) -> RetrieverProtocol:
    """Build retriever from settings (graceful degradation).

    Degradation order:
      HybridRetriever (BM25 + Dense + Reranker)
      → BM25-only (if Qdrant unavailable)
      → EmptyRetriever (if no law files; LLM-only analysis)
    """
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.rag.ingestion.chunking import build_nodes
    from medmkt.rag.retrieval.searcher import BM25Backend, HybridRetriever

    try:
        results = parse_all(settings.laws_dir)
        all_articles = [a for arts in results.values() for a in arts]
        nodes = build_nodes(all_articles)

        if not nodes:
            return _EmptyRetriever()  # type: ignore[return-value]

        bm25 = BM25Backend(nodes)

        try:
            from qdrant_client import QdrantClient
            from llama_index.vector_stores.qdrant import QdrantVectorStore
            from llama_index.core import VectorStoreIndex
            from llama_index.core.storage.storage_context import StorageContext
            from medmkt.rag.retrieval.embedder import get_embed_model
            from medmkt.rag.retrieval.searcher import DenseBackend, FlagReranker

            client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
            vector_store = QdrantVectorStore(
                client=client, collection_name=settings.qdrant_collection
            )
            storage_ctx = StorageContext.from_defaults(vector_store=vector_store)
            embed_model = get_embed_model(settings)
            index = VectorStoreIndex.from_vector_store(
                vector_store, embed_model=embed_model  # type: ignore[arg-type]
            )
            dense = DenseBackend(index=index, embed_model=embed_model)

            reranker = None
            try:
                reranker = FlagReranker(
                    model_name=settings.reranker_model, hf_home=settings.hf_home
                )
            except Exception:  # noqa: BLE001
                pass

            return HybridRetriever(bm25=bm25, dense=dense, reranker=reranker)
        except Exception:  # noqa: BLE001
            return HybridRetriever(bm25=bm25)

    except Exception:  # noqa: BLE001
        return _EmptyRetriever()  # type: ignore[return-value]


def _build_llm(settings: Any) -> LLMClient:
    """Build LLM client from settings.

    Priority: OpenAI → Anthropic → Ollama (local).
    When Anthropic key is set but cloud_model is an OpenAI model name,
    falls back to _ANTHROPIC_DEFAULT_MODEL automatically.
    """
    if settings.openai_api_key:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=settings.cloud_model, api_key=settings.openai_api_key)

    if settings.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic

        model = settings.cloud_model
        if not model.startswith("claude"):
            model = _ANTHROPIC_DEFAULT_MODEL

        return ChatAnthropic(model=model, api_key=settings.anthropic_api_key)

    from langchain_ollama import ChatOllama

    return ChatOllama(model=settings.ollama_model, base_url=settings.ollama_base_url)
