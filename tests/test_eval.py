"""Unit tests for evaluation framework: metrics, loader, runner."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from eval.loader import EvalQuery, load_eval_dataset, resolve_relevant_ids
from eval.metrics import (
    average_precision,
    mean_metric,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from eval.runner import (
    EvalReport,
    QueryResult,
    _normalize_hits,
    _retriever_search,
    compare_retrievers,
    run_eval,
)


class TestMetrics:
    """Pure function metrics tests (18 tests)."""

    # precision_at_k
    def test_precision_at_k_perfect(self):
        """All retrieved are relevant."""
        retrieved = ["a", "b", "c"]
        relevant = {"a", "b", "c"}
        assert precision_at_k(retrieved, relevant, k=3) == 1.0

    def test_precision_at_k_zero(self):
        """No relevant items retrieved."""
        retrieved = ["a", "b", "c"]
        relevant = {"x", "y"}
        assert precision_at_k(retrieved, relevant, k=3) == 0.0

    def test_precision_at_k_partial(self):
        """Half of top-k are relevant."""
        retrieved = ["a", "b", "c", "d"]
        relevant = {"a", "c"}
        assert precision_at_k(retrieved, relevant, k=4) == 0.5

    def test_precision_at_k_cutoff(self):
        """Respects k cutoff."""
        retrieved = ["a", "b", "c", "d"]
        relevant = {"c", "d"}
        assert precision_at_k(retrieved, relevant, k=2) == 0.0

    def test_precision_at_k_zero_k(self):
        """k=0 returns 0.0."""
        retrieved = ["a", "b"]
        relevant = {"a", "b"}
        assert precision_at_k(retrieved, relevant, k=0) == 0.0

    # recall_at_k
    def test_recall_at_k_perfect(self):
        """All relevant items in top-k."""
        retrieved = ["a", "b", "c"]
        relevant = {"a", "b"}
        assert recall_at_k(retrieved, relevant, k=3) == 1.0

    def test_recall_at_k_zero(self):
        """No relevant items in top-k."""
        retrieved = ["a", "b"]
        relevant = {"x", "y"}
        assert recall_at_k(retrieved, relevant, k=2) == 0.0

    def test_recall_at_k_partial(self):
        """1 of 2 relevant items found."""
        retrieved = ["a", "b", "c"]
        relevant = {"a", "x"}
        assert recall_at_k(retrieved, relevant, k=3) == 0.5

    def test_recall_at_k_empty_relevant(self):
        """Empty relevant set returns 0.0."""
        retrieved = ["a", "b"]
        relevant = set()
        assert recall_at_k(retrieved, relevant, k=2) == 0.0

    # reciprocal_rank
    def test_reciprocal_rank_first(self):
        """First item is relevant."""
        retrieved = ["a", "b", "c"]
        relevant = {"a"}
        assert reciprocal_rank(retrieved, relevant) == 1.0

    def test_reciprocal_rank_third(self):
        """First relevant at rank 3."""
        retrieved = ["x", "y", "a"]
        relevant = {"a"}
        assert reciprocal_rank(retrieved, relevant) == 1.0 / 3

    def test_reciprocal_rank_none(self):
        """No relevant item."""
        retrieved = ["a", "b"]
        relevant = {"x"}
        assert reciprocal_rank(retrieved, relevant) == 0.0

    # ndcg_at_k
    def test_ndcg_at_k_perfect(self):
        """All top-k are grade 2 (perfect)."""
        retrieved = ["a", "b"]
        relevance_map = {"a": 2, "b": 2}
        ndcg = ndcg_at_k(retrieved, relevance_map, k=2)
        assert 0.99 < ndcg <= 1.0  # floating point tolerance

    def test_ndcg_at_k_zero(self):
        """No relevant items."""
        retrieved = ["a", "b"]
        relevance_map = {}
        assert ndcg_at_k(retrieved, relevance_map, k=2) == 0.0

    def test_ndcg_at_k_graded(self):
        """Mix of grade 2 and 1."""
        retrieved = ["a", "b", "c"]
        relevance_map = {"a": 2, "b": 1, "c": 0}
        ndcg = ndcg_at_k(retrieved, relevance_map, k=3)
        assert 0.0 < ndcg < 1.0

    def test_ndcg_at_k_zero_k(self):
        """k=0 returns 0.0."""
        retrieved = ["a", "b"]
        relevance_map = {"a": 2}
        assert ndcg_at_k(retrieved, relevance_map, k=0) == 0.0

    # average_precision
    def test_average_precision_perfect(self):
        """All relevant items ranked first."""
        retrieved = ["a", "b"]
        relevant = {"a", "b"}
        ap = average_precision(retrieved, relevant)
        assert ap == 1.0

    def test_average_precision_zero(self):
        """No relevant items."""
        retrieved = ["a", "b"]
        relevant = set()
        assert average_precision(retrieved, relevant) == 0.0

    def test_average_precision_partial(self):
        """One of two relevant items found at position 2."""
        retrieved = ["x", "a", "y", "b"]
        relevant = {"a", "b"}
        ap = average_precision(retrieved, relevant)
        # P@2=0.5, P@4=0.5; sum = 1.0; mean = 1.0 / 2 = 0.5
        assert ap == 0.5

    def test_average_precision_empty_retrieved(self):
        """Empty retrieved list."""
        retrieved = []
        relevant = {"a"}
        assert average_precision(retrieved, relevant) == 0.0

    # mean_metric
    def test_mean_metric_normal(self):
        """Average of scores."""
        scores = [0.5, 0.7, 0.9]
        assert mean_metric(scores) == pytest.approx((0.5 + 0.7 + 0.9) / 3)

    def test_mean_metric_empty(self):
        """Empty list returns 0.0."""
        assert mean_metric([]) == 0.0


class TestLoader:
    """Loader: EvalQuery parsing and relevance resolution (5 tests)."""

    def test_eval_query_valid(self):
        """Valid EvalQuery construction."""
        eq = EvalQuery(
            query_id="q001",
            query="test",
            relevant_article_nos=["제1조"],
            relevant_granularity="article",
            difficulty="easy",
        )
        assert eq.query_id == "q001"
        assert eq.difficulty == "easy"

    def test_eval_query_optional_notes(self):
        """EvalQuery with optional notes field."""
        eq = EvalQuery(
            query_id="q002",
            query="test",
            relevant_article_nos=["제56조"],
            relevant_granularity="item",
            difficulty="medium",
            notes="Some note",
        )
        assert eq.notes == "Some note"

    def test_load_eval_dataset_valid(self):
        """Load valid JSON benchmark file."""
        data = {
            "queries": [
                {
                    "query_id": "q001",
                    "query": "test",
                    "relevant_article_nos": ["제1조"],
                    "relevant_granularity": "article",
                    "difficulty": "easy",
                }
            ]
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as f:
            json.dump(data, f)
            f.flush()
            try:
                queries = load_eval_dataset(Path(f.name))
                assert len(queries) == 1
                assert queries[0].query_id == "q001"
            finally:
                Path(f.name).unlink()

    def test_resolve_relevant_ids_exact_match(self):
        """Grade 2 for exact article_no + granularity match."""
        node_a = MagicMock()
        node_a.node_id = "node_a"
        node_a.metadata = {"article_no": "제1조", "granularity": "article"}

        query = EvalQuery(
            query_id="q001",
            query="test",
            relevant_article_nos=["제1조"],
            relevant_granularity="article",
            difficulty="easy",
        )

        relevant_ids, rel_map = resolve_relevant_ids(query, [node_a])
        assert "node_a" in relevant_ids
        assert rel_map["node_a"] == 2

    def test_resolve_relevant_ids_partial_match(self):
        """Grade 1 for article_no match but granularity mismatch."""
        node_b = MagicMock()
        node_b.node_id = "node_b"
        node_b.metadata = {"article_no": "제56조", "granularity": "item"}

        query = EvalQuery(
            query_id="q006",
            query="test",
            relevant_article_nos=["제56조"],
            relevant_granularity="paragraph",
            difficulty="medium",
        )

        relevant_ids, rel_map = resolve_relevant_ids(query, [node_b])
        assert "node_b" in relevant_ids
        assert rel_map["node_b"] == 1

    def test_resolve_relevant_ids_granularity_any(self):
        """Grade 2 for any granularity when query is 'any'."""
        node_c = MagicMock()
        node_c.node_id = "node_c"
        node_c.metadata = {"article_no": "제56조", "granularity": "item"}

        query = EvalQuery(
            query_id="q010",
            query="test",
            relevant_article_nos=["제1조", "제56조", "제56조의2"],
            relevant_granularity="any",
            difficulty="hard",
        )

        relevant_ids, rel_map = resolve_relevant_ids(query, [node_c])
        assert "node_c" in relevant_ids
        assert rel_map["node_c"] == 2


class TestRunner:
    """Runner: normalization, duck typing, evaluation (6 tests)."""

    def test_normalize_hits_with_node_attribute(self):
        """Normalize NodeWithScore format (has .node attribute)."""
        hit1 = MagicMock()
        hit1.node = MagicMock()
        hit1.node.node_id = "id1"

        hit2 = MagicMock()
        hit2.node = MagicMock()
        hit2.node.node_id = "id2"

        result = _normalize_hits([hit1, hit2])
        assert result == ["id1", "id2"]

    def test_normalize_hits_with_tuple(self):
        """Normalize (TextNode, float) tuple format."""
        node1 = MagicMock()
        node1.node_id = "id1"

        node2 = MagicMock()
        node2.node_id = "id2"

        result = _normalize_hits([(node1, 0.9), (node2, 0.7)])
        assert result == ["id1", "id2"]

    def test_normalize_hits_invalid_type(self):
        """Raise TypeError for unknown hit format."""
        with pytest.raises(TypeError):
            _normalize_hits(["plain_string"])

    def test_retriever_search_with_retrieve_method(self):
        """Duck typing: dispatch to retrieve() if present."""
        retriever = MagicMock()
        node = MagicMock()
        node.node_id = "id1"
        hit = MagicMock()
        hit.node = node
        retriever.retrieve.return_value = [hit]
        retriever.search = None

        result = _retriever_search(retriever, "test query", top_k=10)
        assert result == ["id1"]
        retriever.retrieve.assert_called_once_with("test query", 10)

    def test_retriever_search_with_search_method(self):
        """Duck typing: dispatch to search() if retrieve absent."""
        retriever = MagicMock()
        node = MagicMock()
        node.node_id = "id2"
        retriever.retrieve = None
        retriever.search.return_value = [(node, 0.8)]

        result = _retriever_search(retriever, "test query", top_k=5)
        assert result == ["id2"]
        retriever.search.assert_called_once_with("test query", 5)

    def test_run_eval_basic(self):
        """Run evaluation with mock retriever."""
        node_a = MagicMock()
        node_a.node_id = "node_a"
        node_a.metadata = {"article_no": "제1조", "granularity": "article", "citation": "Article 1"}

        retriever = MagicMock()
        hit = MagicMock()
        hit.node = node_a
        retriever.retrieve.return_value = [hit]

        query = EvalQuery(
            query_id="q001",
            query="test",
            relevant_article_nos=["제1조"],
            relevant_granularity="article",
            difficulty="easy",
        )

        report = run_eval(retriever, [query], [node_a], k=10, retriever_name="test_retriever")

        assert report.retriever_name == "test_retriever"
        assert report.k == 10
        assert len(report.per_query) == 1
        assert report.per_query[0].query_id == "q001"
        assert report.per_query[0].precision_at_k == 1.0

    def test_compare_retrievers_dict(self):
        """Compare multiple retrievers in one call."""
        node = MagicMock()
        node.node_id = "n1"
        node.metadata = {"article_no": "제1조", "granularity": "article"}

        retriever1 = MagicMock()
        hit1 = MagicMock()
        hit1.node = node
        retriever1.retrieve.return_value = [hit1]

        retriever2 = MagicMock()
        hit2 = MagicMock()
        hit2.node = node
        retriever2.retrieve.return_value = [hit2]

        retrievers = {"r1": retriever1, "r2": retriever2}

        query = EvalQuery(
            query_id="q001",
            query="test",
            relevant_article_nos=["제1조"],
            relevant_granularity="article",
            difficulty="easy",
        )

        results = compare_retrievers(retrievers, [query], [node], k=10)

        assert "r1" in results
        assert "r2" in results
        assert results["r1"].retriever_name == "r1"
        assert results["r2"].retriever_name == "r2"


class TestGetOrCreateCollection:
    """Helper tests for collection management (2 tests)."""

    def test_eval_report_serialization(self):
        """EvalReport can be serialized to dict."""
        qr = QueryResult(
            query_id="q001",
            query="test",
            precision_at_k=1.0,
            recall_at_k=1.0,
            ndcg_at_k=1.0,
            mrr=1.0,
            average_precision=1.0,
            retrieved_ids=["a"],
            relevant_ids=["a"],
            retrieved_citations=["Article 1"],
            relevant_citations=["Article 1"],
            difficulty="easy",
        )
        report = EvalReport(
            run_id="test_run",
            retriever_name="test",
            k=10,
            mean_precision=1.0,
            mean_recall=1.0,
            mean_ndcg=1.0,
            mean_mrr=1.0,
            mean_ap=1.0,
            per_query=[qr],
            timestamp="2026-04-24T00:00:00Z",
        )
        dumped = report.model_dump()
        assert dumped["run_id"] == "test_run"
        assert len(dumped["per_query"]) == 1

    def test_query_result_citations(self):
        """QueryResult includes citation fields."""
        qr = QueryResult(
            query_id="q002",
            query="test",
            precision_at_k=0.5,
            recall_at_k=0.5,
            ndcg_at_k=0.5,
            mrr=0.5,
            average_precision=0.5,
            retrieved_ids=["a", "b"],
            relevant_ids=["a"],
            retrieved_citations=["Article 1", "Article 2"],
            relevant_citations=["Article 1"],
            difficulty="medium",
        )
        assert len(qr.retrieved_citations) == 2
        assert qr.retrieved_citations[0] == "Article 1"


class TestLawIndexer:
    """Integration test for law indexer with real node structure (1 test)."""

    def test_run_eval_with_multiple_nodes(self):
        """Evaluation with multiple nodes and queries."""
        node_1 = MagicMock()
        node_1.node_id = "node_1"
        node_1.metadata = {"article_no": "제1조", "granularity": "article", "citation": "Article 1"}

        node_56 = MagicMock()
        node_56.node_id = "node_56"
        node_56.metadata = {"article_no": "제56조", "granularity": "article", "citation": "Article 56"}

        retriever = MagicMock()
        hit1 = MagicMock()
        hit1.node = node_1
        hit56 = MagicMock()
        hit56.node = node_56
        retriever.retrieve.side_effect = [[hit1], [hit56, hit1]]

        queries = [
            EvalQuery(
                query_id="q001",
                query="test1",
                relevant_article_nos=["제1조"],
                relevant_granularity="article",
                difficulty="easy",
            ),
            EvalQuery(
                query_id="q010",
                query="test2",
                relevant_article_nos=["제1조", "제56조"],
                relevant_granularity="any",
                difficulty="hard",
            ),
        ]

        report = run_eval(retriever, queries, [node_1, node_56], k=10, retriever_name="hybrid")

        assert len(report.per_query) == 2
        assert report.per_query[0].precision_at_k == 1.0
        assert report.per_query[1].precision_at_k == 1.0
