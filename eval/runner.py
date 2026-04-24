"""Eval runner: run_eval, compare_retrievers, report I/O."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from eval.loader import EvalQuery, resolve_relevant_ids
from eval.metrics import (
    average_precision,
    mean_metric,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

if TYPE_CHECKING:
    from llama_index.core.schema import TextNode


def _normalize_hits(raw_hits: list[Any]) -> list[str]:
    """Extract ordered node IDs from either retriever output format.

    Accepts:
      - list[NodeWithScore]  (HybridRetriever.retrieve())
      - list[tuple[TextNode, float]]  (BM25Backend.search())

    Returns:
        List of node_id strings in rank order.
    """
    ids: list[str] = []
    for hit in raw_hits:
        if hasattr(hit, "node"):
            ids.append(hit.node.node_id)
        elif isinstance(hit, tuple):
            ids.append(hit[0].node_id)
        else:
            raise TypeError(f"Unexpected hit type: {type(hit)}")
    return ids


def _retriever_search(retriever: Any, query: str, top_k: int) -> list[str]:
    """Dispatch to retrieve() or search() depending on what the retriever has."""
    if hasattr(retriever, "retrieve"):
        raw = retriever.retrieve(query, top_k)
    elif hasattr(retriever, "search"):
        raw = retriever.search(query, top_k)
    else:
        raise AttributeError(
            f"{type(retriever).__name__} has neither retrieve() nor search()."
        )
    return _normalize_hits(raw)


class QueryResult(BaseModel):
    """Per-query evaluation result."""

    query_id: str
    query: str
    precision_at_k: float
    recall_at_k: float
    ndcg_at_k: float
    mrr: float
    average_precision: float
    retrieved_ids: list[str]
    relevant_ids: list[str]
    retrieved_citations: list[str]
    relevant_citations: list[str]
    difficulty: str


class EvalReport(BaseModel):
    """Complete evaluation report."""

    run_id: str
    retriever_name: str
    k: int
    mean_precision: float
    mean_recall: float
    mean_ndcg: float
    mean_mrr: float
    mean_ap: float
    per_query: list[QueryResult]
    timestamp: str


def run_eval(
    retriever: Any,
    queries: list[EvalQuery],
    nodes: list[TextNode],
    k: int = 10,
    retriever_name: str = "unknown",
) -> EvalReport:
    """Run retrieval evaluation over all queries.

    Args:
        retriever: Any object with retrieve(query, top_k) or search(query, top_k).
        queries: List of EvalQuery from load_eval_dataset().
        nodes: Full list of TextNode objects in the corpus.
        k: Top-k cutoff for all metrics.
        retriever_name: Label for the report.

    Returns:
        EvalReport with per-query and aggregate metrics.
    """
    node_by_id: dict[str, TextNode] = {n.node_id: n for n in nodes}
    per_query_results: list[QueryResult] = []

    for eq in queries:
        retrieved_ids = _retriever_search(retriever, eq.query, top_k=k)
        relevant_ids, relevance_map = resolve_relevant_ids(eq, nodes)

        p_k = precision_at_k(retrieved_ids, relevant_ids, k)
        r_k = recall_at_k(retrieved_ids, relevant_ids, k)
        nk = ndcg_at_k(retrieved_ids, relevance_map, k)
        mrr = reciprocal_rank(retrieved_ids, relevant_ids)
        ap = average_precision(retrieved_ids, relevant_ids)

        def _citation(nid: str) -> str:
            n = node_by_id.get(nid)
            return n.metadata.get("citation", nid) if n else nid

        per_query_results.append(
            QueryResult(
                query_id=eq.query_id,
                query=eq.query,
                precision_at_k=p_k,
                recall_at_k=r_k,
                ndcg_at_k=nk,
                mrr=mrr,
                average_precision=ap,
                retrieved_ids=retrieved_ids,
                relevant_ids=list(relevant_ids),
                retrieved_citations=[_citation(nid) for nid in retrieved_ids],
                relevant_citations=[_citation(nid) for nid in relevant_ids],
                difficulty=eq.difficulty,
            )
        )

    return EvalReport(
        run_id=str(uuid.uuid4())[:8],
        retriever_name=retriever_name,
        k=k,
        mean_precision=mean_metric([r.precision_at_k for r in per_query_results]),
        mean_recall=mean_metric([r.recall_at_k for r in per_query_results]),
        mean_ndcg=mean_metric([r.ndcg_at_k for r in per_query_results]),
        mean_mrr=mean_metric([r.mrr for r in per_query_results]),
        mean_ap=mean_metric([r.average_precision for r in per_query_results]),
        per_query=per_query_results,
        timestamp=datetime.now(tz=timezone.utc).isoformat(),
    )


def compare_retrievers(
    retrievers: dict[str, Any],
    queries: list[EvalQuery],
    nodes: list[TextNode],
    k: int = 10,
) -> dict[str, EvalReport]:
    """Evaluate multiple retrievers on the same query set.

    Args:
        retrievers: {"bm25": BM25Backend, "hybrid": HybridRetriever, ...}
        queries: Shared query list.
        nodes: Shared node corpus.
        k: Cutoff for all metrics.

    Returns:
        Dict mapping retriever name to its EvalReport.
    """
    return {
        name: run_eval(retriever, queries, nodes, k=k, retriever_name=name)
        for name, retriever in retrievers.items()
    }


def save_report(report: EvalReport, out_dir: Path) -> Path:
    """Serialize EvalReport to JSON file.

    Args:
        report: EvalReport to persist.
        out_dir: Directory to write into (must exist).

    Returns:
        Path of the written file.
    """
    date_str = report.timestamp[:10]
    fname = f"{report.retriever_name}_{report.run_id}_{date_str}.json"
    out_path = out_dir / fname
    out_path.write_text(
        json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return out_path


def print_report(report: EvalReport, console: Any) -> None:
    """Pretty-print EvalReport to Rich console."""
    from rich.table import Table

    console.print(
        f"\n[bold]Eval Report — {report.retriever_name}[/bold] "
        f"(k={report.k}, run={report.run_id})"
    )

    agg_table = Table(title="Aggregate Metrics", show_header=True)
    agg_table.add_column("Metric", style="cyan")
    agg_table.add_column("Score", justify="right")
    for label, val in [
        ("Mean P@k", report.mean_precision),
        ("Mean R@k", report.mean_recall),
        ("Mean nDCG@k", report.mean_ndcg),
        ("Mean MRR", report.mean_mrr),
        ("Mean AP", report.mean_ap),
    ]:
        agg_table.add_row(label, f"{val:.4f}")
    console.print(agg_table)

    q_table = Table(title="Per-Query Results", show_header=True)
    for col in ("ID", "Difficulty", "P@k", "R@k", "nDCG@k", "MRR", "AP"):
        q_table.add_column(col, justify="right")
    for qr in report.per_query:
        q_table.add_row(
            qr.query_id,
            qr.difficulty,
            f"{qr.precision_at_k:.3f}",
            f"{qr.recall_at_k:.3f}",
            f"{qr.ndcg_at_k:.3f}",
            f"{qr.mrr:.3f}",
            f"{qr.average_precision:.3f}",
        )
    console.print(q_table)
