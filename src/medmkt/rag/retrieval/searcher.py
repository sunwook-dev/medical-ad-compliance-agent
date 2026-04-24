"""Hybrid retriever: BM25 + Dense + Reranking."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from llama_index.core.schema import TextNode
    from llama_index.core.vector_stores import MetadataFilters

    from medmkt.rag.retrieval.embedder import EmbedModel


@runtime_checkable
class Reranker(Protocol):
    """Reranker interface — can be mock in tests."""

    def rerank(
        self, query: str, nodes: list[TextNode], top_k: int
    ) -> list[tuple[TextNode, float]]:
        """Rerank nodes by cross-encoder similarity to query."""
        ...


class BM25Backend:
    """BM25 sparse retrieval. Whitespace tokenizer, no external deps needed."""

    def __init__(self, nodes: list[TextNode]) -> None:
        """Initialize with nodes list.

        Args:
            nodes: List of TextNode objects.
        """
        from rank_bm25 import BM25Okapi

        self._nodes = nodes
        tokenized = [node.text.split() for node in nodes]
        self._bm25 = BM25Okapi(tokenized)

    def search(
        self,
        query: str,
        top_k: int = 20,
        filters: dict[str, str] | None = None,
    ) -> list[tuple[TextNode, float]]:
        """Search by BM25 score.

        Args:
            query: Query string.
            top_k: Number of results to return.
            filters: Metadata filters (AND logic). E.g. {"law_name": "의료법"}.

        Returns:
            List of (TextNode, score) tuples, sorted by score descending.
        """
        tokens = query.split()
        scores: list[float] = self._bm25.get_scores(tokens).tolist()

        ranked = sorted(
            zip(self._nodes, scores, strict=True),
            key=lambda x: x[1],
            reverse=True,
        )

        if filters:
            ranked = [
                (n, s)
                for n, s in ranked
                if all(n.metadata.get(k) == v for k, v in filters.items())
            ]

        return ranked[:top_k]


class DenseBackend:
    """Dense retrieval via VectorStoreIndex (Qdrant + bge-m3)."""

    def __init__(
        self,
        index: Any,
        embed_model: EmbedModel,
        similarity_top_k: int = 20,
    ) -> None:
        """Initialize with VectorStoreIndex and embed model.

        Args:
            index: LlamaIndex VectorStoreIndex instance.
            embed_model: Embedding model.
            similarity_top_k: Number of results to request from retriever.
        """
        self._retriever = index.as_retriever(
            similarity_top_k=similarity_top_k,
            embed_model=embed_model,  # type: ignore[arg-type]
        )

    def search(
        self, query: str, filters: MetadataFilters | None = None
    ) -> list[tuple[TextNode, float]]:
        """Search by cosine similarity in vector space.

        Args:
            query: Query string.
            filters: LlamaIndex MetadataFilters.

        Returns:
            List of (TextNode, score) tuples sorted by cosine similarity.
        """
        nodes_with_score = self._retriever.retrieve(query)
        return [(nws.node, nws.score or 0.0) for nws in nodes_with_score]


class FlagReranker:
    """BAAI/bge-reranker-v2-m3 wrapper. Lazy loads on first rerank call."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        hf_home: str | None = None,
        _model: Any | None = None,
    ) -> None:
        """Initialize reranker with lazy loading.

        Args:
            model_name: HuggingFace model ID.
            hf_home: Cache directory.
            _model: For testing — inject a pre-built model mock.
        """
        self._model_name = model_name
        self._hf_home = hf_home
        self.__model = _model

    def _ensure_loaded(self) -> Any:
        """Load model on first call."""
        if self.__model is None:
            from FlagEmbedding import FlagReranker as _FR

            if self._hf_home:
                os.environ.setdefault("HF_HOME", self._hf_home)

            self.__model = _FR(self._model_name, use_fp16=True)
        return self.__model

    def rerank(
        self, query: str, nodes: list[TextNode], top_k: int = 10
    ) -> list[tuple[TextNode, float]]:
        """Rerank nodes via cross-encoder.

        Args:
            query: Query string.
            nodes: Candidate nodes to rerank.
            top_k: Number of top results to return.

        Returns:
            List of (TextNode, score) tuples, top_k only, sorted by score descending.
        """
        if not nodes:
            return []

        model = self._ensure_loaded()
        pairs = [[query, node.text] for node in nodes]
        scores: list[float] = model.compute_score(pairs, normalize=True)

        ranked = sorted(
            zip(nodes, scores, strict=True),
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:top_k]


def rrf_fuse(
    bm25_hits: list[tuple[TextNode, float]],
    dense_hits: list[tuple[TextNode, float]],
    k: int = 60,
) -> list[tuple[TextNode, float]]:
    """Reciprocal Rank Fusion: combine BM25 and dense scores.

    Pure function (no I/O). Each input list is assumed sorted by score descending.

    Args:
        bm25_hits: BM25 results, sorted by score descending.
        dense_hits: Dense results, sorted by score descending.
        k: RRF parameter (default 60).

    Returns:
        Deduplicated by node_id, merged via RRF, sorted by RRF score descending.
    """
    scores: dict[str, float] = {}
    nodes: dict[str, TextNode] = {}

    for rank, (node, _) in enumerate(bm25_hits):
        nid = node.node_id
        scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank + 1)
        nodes[nid] = node

    for rank, (node, _) in enumerate(dense_hits):
        nid = node.node_id
        scores[nid] = scores.get(nid, 0.0) + 1.0 / (k + rank + 1)
        nodes[nid] = node

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [(nodes[nid], score) for nid, score in ranked]


def _to_metadata_filters(filters: dict[str, str]) -> MetadataFilters:
    """Convert dict filters to LlamaIndex MetadataFilters.

    Args:
        filters: Dict with key=value pairs.

    Returns:
        MetadataFilters instance (AND logic).
    """
    from llama_index.core.vector_stores import ExactMatchFilter, MetadataFilters

    return MetadataFilters(
        filters=[ExactMatchFilter(key=k, value=v) for k, v in filters.items()]
    )


class HybridRetriever:
    """BM25 + Dense + Reranker pipeline. All backends optional for graceful degradation."""

    def __init__(
        self,
        bm25: BM25Backend,
        dense: DenseBackend | None = None,
        reranker: Reranker | None = None,
        rrf_k: int = 60,
        candidate_k: int = 20,
    ) -> None:
        """Initialize hybrid retriever.

        Args:
            bm25: BM25Backend instance (required).
            dense: DenseBackend instance (optional; if None, BM25 only).
            reranker: Reranker instance (optional; if None, return RRF result as-is).
            rrf_k: RRF parameter.
            candidate_k: Number of candidates to fetch from each backend before fusion.
        """
        self._bm25 = bm25
        self._dense = dense
        self._reranker = reranker
        self._rrf_k = rrf_k
        self._candidate_k = candidate_k

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        filters: dict[str, str] | None = None,
    ) -> list[Any]:
        """Retrieve and rank results.

        Args:
            query: Query string.
            top_k: Number of final results.
            filters: Metadata filters (passed to both backends).

        Returns:
            List of NodeWithScore (LlamaIndex schema).
        """
        from llama_index.core.schema import NodeWithScore

        bm25_hits = self._bm25.search(
            query, top_k=self._candidate_k, filters=filters
        )

        if self._dense is not None:
            llama_filters = _to_metadata_filters(filters) if filters else None
            dense_hits = self._dense.search(query, filters=llama_filters)
        else:
            dense_hits = []

        fused = rrf_fuse(bm25_hits, dense_hits, k=self._rrf_k)

        if self._reranker is not None:
            fused_nodes = [n for n, _ in fused]
            reranked = self._reranker.rerank(query, fused_nodes, top_k=top_k)
        else:
            reranked = fused[:top_k]

        return [NodeWithScore(node=n, score=s) for n, s in reranked]
