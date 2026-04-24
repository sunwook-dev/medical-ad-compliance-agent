"""Tests for hybrid retrieval with mocked external dependencies."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("rank_bm25")
pytest.importorskip("llama_index.core")

from llama_index.core.schema import TextNode, NodeWithScore

from medmkt.rag.ingestion.chunking import build_nodes
from medmkt.rag.ingestion.parse import parse_law_payload
from medmkt.rag.retrieval.searcher import (
    BM25Backend,
    DenseBackend,
    FlagReranker,
    HybridRetriever,
    Reranker,
    rrf_fuse,
)


@pytest.fixture()
def sample_nodes(law_sample_payload) -> list[TextNode]:
    """Create TextNode list from fixture."""
    arts = parse_law_payload(law_sample_payload)
    return build_nodes(arts)


class TestBM25Backend:
    """BM25 retrieval — no external dependencies."""

    def test_returns_top_k_results(self, sample_nodes):
        """search() respects top_k limit."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("의료광고 금지", top_k=3)
        assert len(results) <= 3
        assert all(isinstance(n, TextNode) for n, _ in results)

    def test_results_sorted_descending(self, sample_nodes):
        """Results sorted by score descending."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("의료광고")
        scores = [s for _, s in results]
        assert scores == sorted(scores, reverse=True)

    def test_filter_by_law_name(self, sample_nodes):
        """Filter by law_name metadata."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("광고", filters={"law_name": "의료법"})
        assert all(n.metadata["law_name"] == "의료법" for n, _ in results)

    def test_filter_by_granularity(self, sample_nodes):
        """Filter by granularity metadata."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("광고", filters={"granularity": "article"})
        assert all(n.metadata["granularity"] == "article" for n, _ in results)

    def test_relevant_article_ranks_high(self, sample_nodes):
        """Relevant articles appear in top results."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("신의료기술 광고 금지")
        top_nodes = [n for n, _ in results[:3]]
        citations = [n.metadata.get("article_no") for n in top_nodes]
        assert "제56조" in citations

    def test_empty_query_returns_list(self, sample_nodes):
        """Empty query doesn't crash."""
        bm25 = BM25Backend(sample_nodes)
        results = bm25.search("")
        assert isinstance(results, list)


class TestRrfFuse:
    """RRF pure function — the core merging logic."""

    def make_node(self, text: str = "dummy") -> TextNode:
        """Factory for TextNode."""
        return TextNode(text=text)

    def test_empty_inputs_return_empty(self):
        """Empty inputs yield empty output."""
        assert rrf_fuse([], []) == []

    def test_bm25_only(self):
        """BM25 results alone are returned in RRF order."""
        n1, n2 = self.make_node("a"), self.make_node("b")
        result = rrf_fuse([(n1, 10.0), (n2, 5.0)], [])
        ids = [n.node_id for n, _ in result]
        assert ids[0] == n1.node_id

    def test_dense_only(self):
        """Dense results alone are returned in RRF order."""
        n1, n2 = self.make_node("a"), self.make_node("b")
        result = rrf_fuse([], [(n1, 0.95), (n2, 0.80)])
        ids = [n.node_id for n, _ in result]
        assert ids[0] == n1.node_id

    def test_shared_node_accumulates_score(self):
        """Same node in both lists gets accumulated RRF score."""
        shared = self.make_node("shared")
        other = self.make_node("other")
        bm25_hits = [(shared, 1.0)]
        dense_hits = [(shared, 1.0), (other, 0.5)]
        result = rrf_fuse(bm25_hits, dense_hits)

        shared_score = next(s for n, s in result if n.node_id == shared.node_id)
        other_score = next(s for n, s in result if n.node_id == other.node_id)
        assert shared_score > other_score

    def test_output_sorted_descending(self):
        """Output always sorted by RRF score descending."""
        nodes = [self.make_node(str(i)) for i in range(5)]
        hits = list(zip(nodes, [5.0, 4.0, 3.0, 2.0, 1.0]))
        result = rrf_fuse(hits, [])
        scores = [s for _, s in result]
        assert scores == sorted(scores, reverse=True)

    def test_deduplication(self):
        """Duplicate node_ids appear only once in output."""
        n = self.make_node("dup")
        result = rrf_fuse([(n, 1.0)], [(n, 1.0)])
        node_ids = [x.node_id for x, _ in result]
        assert len(node_ids) == len(set(node_ids))

    def test_k_parameter_affects_scores(self):
        """Smaller k yields higher RRF scores."""
        n = self.make_node()
        result_k60 = rrf_fuse([(n, 1.0)], [], k=60)
        result_k10 = rrf_fuse([(n, 1.0)], [], k=10)
        score_k60 = result_k60[0][1]
        score_k10 = result_k10[0][1]
        assert score_k10 > score_k60


class TestHybridRetriever:
    """HybridRetriever integration — DenseBackend and Reranker mocked."""

    @pytest.fixture()
    def retriever_bm25_only(self, sample_nodes) -> HybridRetriever:
        """Retriever with BM25 backend only."""
        bm25 = BM25Backend(sample_nodes)
        return HybridRetriever(bm25=bm25, dense=None, reranker=None)

    @pytest.fixture()
    def retriever_with_mocks(self, sample_nodes) -> HybridRetriever:
        """Retriever with mocked Dense and Reranker backends."""
        bm25 = BM25Backend(sample_nodes)
        mock_dense = MagicMock(spec=DenseBackend)
        mock_dense.search.return_value = [
            (sample_nodes[0], 0.95),
            (sample_nodes[1], 0.80),
        ]
        return HybridRetriever(bm25=bm25, dense=mock_dense, reranker=None)

    def test_retrieve_returns_node_with_score(self, retriever_bm25_only):
        """Results are NodeWithScore instances."""
        results = retriever_bm25_only.retrieve("의료광고", top_k=5)
        assert all(isinstance(r, NodeWithScore) for r in results)

    def test_retrieve_respects_top_k(self, retriever_bm25_only):
        """Results count <= top_k."""
        results = retriever_bm25_only.retrieve("광고", top_k=3)
        assert len(results) <= 3

    def test_bm25_only_mode(self, sample_nodes):
        """BM25-only mode works without dense backend."""
        retriever = HybridRetriever(bm25=BM25Backend(sample_nodes))
        results = retriever.retrieve("의료광고")
        assert isinstance(results, list)
        assert len(results) > 0

    def test_dense_backend_called(self, retriever_with_mocks):
        """Dense backend search() is called."""
        retriever_with_mocks.retrieve("광고 규제")
        retriever_with_mocks._dense.search.assert_called_once()

    def test_reranker_called_with_query(self, sample_nodes):
        """Reranker.rerank() is called with correct arguments."""
        mock_reranker = MagicMock(spec=Reranker)
        mock_reranker.rerank.return_value = [(sample_nodes[0], 0.99)]
        retriever = HybridRetriever(
            bm25=BM25Backend(sample_nodes),
            reranker=mock_reranker,
        )
        retriever.retrieve("광고 규제", top_k=5)
        mock_reranker.rerank.assert_called_once()
        call_args = mock_reranker.rerank.call_args
        assert call_args.args[0] == "광고 규제"

    def test_reranker_none_graceful_degradation(self, sample_nodes):
        """Reranker=None returns RRF result without reranking."""
        retriever = HybridRetriever(
            bm25=BM25Backend(sample_nodes),
            reranker=None,
        )
        results = retriever.retrieve("의료광고")
        assert isinstance(results, list)

    def test_filter_propagated_to_bm25(self, sample_nodes):
        """Filters applied to BM25 backend."""
        retriever = HybridRetriever(bm25=BM25Backend(sample_nodes))
        results = retriever.retrieve(
            "광고", filters={"granularity": "article"}
        )
        for r in results:
            assert r.node.metadata["granularity"] == "article"

    def test_top_k_enforced_after_reranking(self, sample_nodes):
        """Final result count respects top_k even with reranker."""
        mock_reranker = MagicMock(spec=Reranker)
        # Reranker returns more than requested
        all_nodes = sample_nodes[:5]
        mock_reranker.rerank.return_value = [
            (n, 0.95 - i * 0.05) for i, n in enumerate(all_nodes)
        ]
        retriever = HybridRetriever(
            bm25=BM25Backend(sample_nodes),
            reranker=mock_reranker,
        )
        results = retriever.retrieve("광고", top_k=2)
        assert len(results) == 2


class TestGetOrCreateCollection:
    """Qdrant collection helper — mocked client."""

    pytest.importorskip("qdrant_client")

    def test_creates_collection_when_absent(self):
        """create_collection() called when collection doesn't exist."""
        from medmkt.rag.retrieval.indexer import get_or_create_collection

        mock_client = MagicMock()
        mock_client.get_collections.return_value.collections = []
        get_or_create_collection(mock_client, "test_col", dim=1024)
        mock_client.create_collection.assert_called_once()

    def test_skips_creation_when_exists(self):
        """create_collection() not called when collection exists."""
        from medmkt.rag.retrieval.indexer import get_or_create_collection

        mock_client = MagicMock()
        existing = MagicMock()
        existing.name = "test_col"
        mock_client.get_collections.return_value.collections = [existing]
        get_or_create_collection(mock_client, "test_col", dim=1024)
        mock_client.create_collection.assert_not_called()


class TestLawIndexer:
    """LawIndexer — Qdrant and VectorStoreIndex mocked."""

    pytest.importorskip("qdrant_client")
    pytest.importorskip("llama_index.vector_stores.qdrant")

    def test_build_index_calls_vector_store(self, sample_nodes):
        """VectorStoreIndex initialized with correct arguments."""
        from medmkt.rag.retrieval.embedder import EmbedModel
        from medmkt.rag.retrieval.indexer import LawIndexer

        mock_embed = MagicMock(spec=EmbedModel)
        mock_vector_store = MagicMock()

        with patch(
            "medmkt.rag.retrieval.indexer.VectorStoreIndex"
        ) as mock_vsi, patch(
            "medmkt.rag.retrieval.indexer.StorageContext"
        ) as mock_sc:
            mock_sc.from_defaults.return_value = MagicMock()
            indexer = LawIndexer(embed_model=mock_embed, vector_store=mock_vector_store)
            indexer.build_index(sample_nodes)

        mock_vsi.assert_called_once()
        call_kwargs = mock_vsi.call_args.kwargs
        assert call_kwargs["nodes"] == sample_nodes
        assert call_kwargs["embed_model"] == mock_embed
