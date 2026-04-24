"""Tests for chunking.build_nodes.

Skipped as a whole if llama-index-core isn't installed so fresh clones that
haven't yet run `make install` don't fail test discovery.
"""

from __future__ import annotations

import pytest

pytest.importorskip("llama_index.core")

from medmkt.rag.ingestion.chunking import build_nodes, build_nodes_flat  # noqa: E402
from medmkt.rag.ingestion.parse import parse_law_payload  # noqa: E402


class TestBuildNodes:
    def test_produces_one_node_per_article(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        assert len(nodes) == len(arts)

    def test_metadata_carries_citation(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        assert any(
            n.metadata.get("citation") == "의료법 제56조" for n in nodes
        )

    def test_metadata_includes_hierarchy(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        art56 = next(
            n for n in nodes
            if n.metadata["article_no"] == "제56조" and n.metadata["granularity"] == "article"
        )
        assert art56.metadata["part"] == "제3편"
        assert art56.metadata["chapter"] == "제2장"

    def test_paragraph_has_parent_relationship(self, law_sample_payload):
        from llama_index.core.schema import NodeRelationship

        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        paragraphs = [
            n for n in nodes
            if n.metadata["granularity"] == "paragraph"
            and n.metadata["article_no"] == "제56조"
        ]
        assert paragraphs, "fixture should yield paragraph nodes for 제56조"
        assert all(NodeRelationship.PARENT in p.relationships for p in paragraphs)

    def test_item_parent_points_to_article_not_paragraph(self, law_sample_payload):
        """Auto-merging is article-level; items collapse straight to 조."""
        from llama_index.core.schema import NodeRelationship

        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        article_node_ids = {
            n.node_id for n in nodes if n.metadata["granularity"] == "article"
        }
        for n in nodes:
            if n.metadata["granularity"] == "item":
                parent = n.relationships[NodeRelationship.PARENT]
                assert parent.node_id in article_node_ids

    def test_embedding_text_includes_citation_header(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        nodes = build_nodes(arts)
        art56 = next(
            n for n in nodes
            if n.metadata["article_no"] == "제56조"
            and n.metadata["granularity"] == "article"
        )
        assert art56.text.startswith("의료법 제56조")
        assert "의료광고의 금지 등" in art56.text

    def test_build_nodes_flat_filters(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        only_articles = build_nodes_flat(arts, granularity="article")
        assert all(n.metadata["granularity"] == "article" for n in only_articles)
