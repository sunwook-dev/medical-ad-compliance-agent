"""StateGraph construction for compliance agent."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, StateGraph

from medmkt.agents.nodes import (
    LLMClient,
    RetrieverProtocol,
    build_report,
    make_analyze_node,
    make_retrieve_node,
    make_rewrite_node,
    should_rewrite,
)
from medmkt.agents.state import AgentState
from medmkt.config import get_settings


def build_graph(
    retriever: RetrieverProtocol,
    llm: LLMClient,
) -> Any:
    """Assemble StateGraph with injected dependencies.

    Args:
        retriever: Retriever instance (HybridRetriever, BM25Backend, or Mock).
        llm: LLM client (ChatOpenAI, ChatOllama, or Mock).

    Returns:
        Compiled LangGraph.
    """
    graph = StateGraph(AgentState)

    graph.add_node("retrieve", make_retrieve_node(retriever))
    graph.add_node("analyze", make_analyze_node(llm))
    graph.add_node("rewrite", make_rewrite_node(llm))
    graph.add_node("build_report", build_report)

    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "analyze")
    graph.add_conditional_edges(
        "analyze",
        should_rewrite,
        {
            "rewrite": "rewrite",
            "build_report": "build_report",
        },
    )
    graph.add_edge("rewrite", "build_report")
    graph.add_edge("build_report", END)

    return graph.compile()


@lru_cache(maxsize=1)
def get_compiled_graph() -> Any:
    """Build graph with real LLM and retriever from settings.

    Returns:
        Compiled LangGraph ready for invoke/stream.
    """
    s = get_settings()

    retriever = _build_retriever(s)
    llm = _build_llm(s)

    return build_graph(retriever=retriever, llm=llm)


def _build_retriever(settings: Any) -> RetrieverProtocol:
    """Build retriever from settings (graceful degradation).

    Args:
        settings: Settings instance.

    Returns:
        HybridRetriever or BM25Backend fallback.
    """
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.rag.ingestion.chunking import build_nodes
    from medmkt.rag.retrieval.searcher import BM25Backend, HybridRetriever

    try:
        results = parse_all(settings.laws_dir)
        all_articles = [a for arts in results.values() for a in arts]
        nodes = build_nodes(all_articles)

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
            return bm25

    except Exception:  # noqa: BLE001
        raise RuntimeError("Failed to build retriever: no law data or indexing error")


def _build_llm(settings: Any) -> LLMClient:
    """Build LLM client from settings.

    Args:
        settings: Settings instance.

    Returns:
        ChatOpenAI, ChatAnthropic, or ChatOllama.
    """
    if settings.openai_api_key:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=settings.cloud_model, api_key=settings.openai_api_key)

    if settings.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=settings.cloud_model, api_key=settings.anthropic_api_key)

    from langchain_ollama import ChatOllama

    return ChatOllama(model=settings.ollama_model, base_url=settings.ollama_base_url)
