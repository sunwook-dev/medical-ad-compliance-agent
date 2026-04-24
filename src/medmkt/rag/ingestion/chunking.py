"""Build LlamaIndex TextNodes from parsed LawArticle objects.

Design choices for W2:
  - Primary retrieval unit is the article-level node (full 조 including 항/호).
    This gives the LLM enough context to reason about nested obligations.
  - Paragraph- and item-level nodes exist as child nodes, linked via
    NodeRelationship.PARENT, so a fine-grained hit can surface the fuller
    parent on demand (LlamaIndex auto-merging retriever will use this).
  - Metadata carries every field needed for citation and filtering:
    law_name, article_no, clause_no, granularity, part/chapter/section path.

LlamaIndex is optional at import time — if not installed yet, importing this
module still works, and `build_nodes` will raise a clear error.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from medmkt.schemas.regulation import LawArticle

if TYPE_CHECKING:
    from llama_index.core.schema import TextNode


def _metadata_for(article: LawArticle) -> dict[str, Any]:
    return {
        "law_name": article.law_name,
        "law_id": article.law_id,
        "article_no": article.article_no,
        "clause_no": article.clause_no,
        "granularity": article.granularity,
        "title": article.title,
        "part": article.part,
        "chapter": article.chapter,
        "section": article.section,
        "sub_section": article.sub_section,
        "hierarchy_path": article.hierarchy_path or None,
        "citation": article.citation,
        "effective_date": article.effective_date.isoformat() if article.effective_date else None,
    }


def _article_text_for_embedding(article: LawArticle) -> str:
    """Prefix text with citation + title so dense retrieval gets free signal."""
    header_parts = [article.citation]
    if article.title:
        header_parts.append(f"({article.title})")
    header = " ".join(header_parts)
    return f"{header}\n{article.text}".strip()


def build_nodes(articles: Iterable[LawArticle]) -> list[TextNode]:
    """Materialise LlamaIndex TextNodes with parent-child relationships.

    One `TextNode` per `LawArticle`. Paragraph/item nodes get a PARENT
    relationship to their owning article node, enabling auto-merging retrieval.
    """
    try:
        from llama_index.core.schema import (
            NodeRelationship,
            RelatedNodeInfo,
            TextNode,
        )
    except ImportError as e:
        raise ImportError(
            "llama-index-core is required for chunking. "
            "Install the project with `uv pip install -e .` first."
        ) from e

    articles = list(articles)

    # First pass: create a node for every article; remember article-level ids
    # keyed by (law_name, article_no) so paragraph/item nodes can link back.
    article_node_by_key: dict[tuple[str, str], TextNode] = {}
    nodes: list[TextNode] = []

    for art in articles:
        node = TextNode(
            text=_article_text_for_embedding(art),
            metadata=_metadata_for(art),
            excluded_embed_metadata_keys=[
                "law_id",
                "effective_date",
                "hierarchy_path",
            ],
            excluded_llm_metadata_keys=["law_id", "effective_date"],
        )
        nodes.append(node)
        if art.granularity == "article":
            article_node_by_key[(art.law_name, art.article_no)] = node

    # Second pass: attach PARENT relationships for paragraph/item nodes
    for art, node in zip(articles, nodes, strict=True):
        if art.granularity == "article":
            continue
        parent = article_node_by_key.get((art.law_name, art.article_no))
        if parent is None:
            continue
        node.relationships[NodeRelationship.PARENT] = RelatedNodeInfo(
            node_id=parent.node_id,
            metadata={"citation": parent.metadata.get("citation")},
        )

    return nodes


def build_nodes_flat(
    articles: Iterable[LawArticle],
    granularity: str = "article",
) -> list[TextNode]:
    """Convenience: build nodes at one fixed granularity only."""
    filtered = [a for a in articles if a.granularity == granularity]
    return build_nodes(filtered)
