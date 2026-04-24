"""Load and resolve evaluation benchmark dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from llama_index.core.schema import TextNode


class EvalQuery(BaseModel):
    """Single evaluation query with gold-standard annotations."""

    query_id: str
    query: str
    relevant_article_nos: list[str]
    relevant_granularity: str
    difficulty: str
    notes: str | None = None


def load_eval_dataset(path: Path) -> list[EvalQuery]:
    """Load retrieval_eval.json into EvalQuery list.

    Args:
        path: Absolute path to the JSON benchmark file.

    Returns:
        Parsed and validated list of EvalQuery objects.

    Raises:
        FileNotFoundError: If path does not exist.
        ValidationError: If JSON schema is malformed.
    """
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [EvalQuery(**q) for q in raw["queries"]]


def resolve_relevant_ids(
    query: EvalQuery,
    nodes: list[TextNode],
) -> tuple[set[str], dict[str, int]]:
    """Map a query's article_nos to concrete node IDs with grading.

    Matching logic:
    1. A node's metadata["article_no"] must be in query.relevant_article_nos.
    2. If query.relevant_granularity == "any", all matching article nodes get
       grade 2.
    3. If query.relevant_granularity matches the node's granularity exactly,
       grade = 2 (full credit).
    4. If article_no matches but granularity differs, grade = 1 (partial credit).

    Args:
        query: EvalQuery with relevant_article_nos and relevant_granularity.
        nodes: All TextNode objects in the index corpus.

    Returns:
        Tuple of:
          - relevant_ids: set[str] of node_ids with grade >= 1
          - relevance_map: dict[node_id, int] — grade 2 or 1 per matched node
    """
    relevant_ids: set[str] = set()
    relevance_map: dict[str, int] = {}

    for node in nodes:
        node_art_no = node.metadata.get("article_no", "")
        node_gran = node.metadata.get("granularity", "")

        if node_art_no not in query.relevant_article_nos:
            continue

        if query.relevant_granularity == "any":
            grade = 2
        elif node_gran == query.relevant_granularity:
            grade = 2
        else:
            grade = 1

        relevant_ids.add(node.node_id)
        relevance_map[node.node_id] = grade

    return relevant_ids, relevance_map
