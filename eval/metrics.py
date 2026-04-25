"""Retrieval evaluation metrics — pure functions, no I/O."""

from __future__ import annotations

import math


def precision_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Proportion of top-k retrieved items that are relevant.

    Args:
        retrieved_ids: Ordered list of retrieved node IDs (rank 1 = index 0).
        relevant_ids: Set of relevant node IDs (gold standard).
        k: Cutoff rank.

    Returns:
        P@k in [0.0, 1.0]. Returns 0.0 if k == 0.
    """
    if k == 0:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for nid in top_k if nid in relevant_ids)
    return hits / k


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Proportion of all relevant items found in top-k retrieved.

    Args:
        retrieved_ids: Ordered list of retrieved node IDs.
        relevant_ids: Set of relevant node IDs.
        k: Cutoff rank.

    Returns:
        R@k in [0.0, 1.0]. Returns 0.0 if relevant_ids is empty.
    """
    if not relevant_ids:
        return 0.0
    top_k = retrieved_ids[:k]
    hits = sum(1 for nid in top_k if nid in relevant_ids)
    return hits / len(relevant_ids)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: set[str]) -> float:
    """Reciprocal of the rank of the first relevant item.

    Args:
        retrieved_ids: Ordered list of retrieved node IDs.
        relevant_ids: Set of relevant node IDs.

    Returns:
        1/rank of first hit, 0.0 if no relevant item found.
    """
    for rank, nid in enumerate(retrieved_ids, start=1):
        if nid in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    retrieved_ids: list[str],
    relevance_map: dict[str, int],
    k: int,
) -> float:
    """Normalized Discounted Cumulative Gain at k.

    Graded relevance scheme:
      - 2: exact match (article_no + granularity both match)
      - 1: partial (article_no matches but granularity differs)
      - 0: not relevant

    Args:
        retrieved_ids: Ordered list of retrieved node IDs.
        relevance_map: {node_id: relevance_grade} — 0 if absent.
        k: Cutoff rank.

    Returns:
        nDCG@k in [0.0, 1.0].
    """
    if k == 0:
        return 0.0

    def dcg(ids: list[str], rel_map: dict[str, int], cutoff: int) -> float:
        score = 0.0
        for rank, nid in enumerate(ids[:cutoff], start=1):
            rel = rel_map.get(nid, 0)
            score += (2**rel - 1) / math.log2(rank + 1)
        return score

    actual_dcg = dcg(retrieved_ids, relevance_map, k)
    ideal_order = sorted(relevance_map.values(), reverse=True)
    ideal_dcg = dcg(
        [f"__ideal_{i}" for i in range(len(ideal_order))],
        {f"__ideal_{i}": g for i, g in enumerate(ideal_order)},
        k,
    )
    if ideal_dcg == 0.0:
        return 0.0
    return actual_dcg / ideal_dcg


def average_precision(retrieved_ids: list[str], relevant_ids: set[str]) -> float:
    """Average Precision across all relevant items.

    Args:
        retrieved_ids: Ordered list of retrieved node IDs.
        relevant_ids: Set of relevant node IDs.

    Returns:
        AP in [0.0, 1.0]. Returns 0.0 if relevant_ids is empty.
    """
    if not relevant_ids:
        return 0.0
    hits = 0
    precision_sum = 0.0
    for rank, nid in enumerate(retrieved_ids, start=1):
        if nid in relevant_ids:
            hits += 1
            precision_sum += hits / rank
    if hits == 0:
        return 0.0
    return precision_sum / len(relevant_ids)


def mean_metric(scores: list[float]) -> float:
    """Arithmetic mean of metric scores.

    Args:
        scores: List of per-query metric values.

    Returns:
        Mean score. Returns 0.0 for empty list.
    """
    if not scores:
        return 0.0
    return sum(scores) / len(scores)


# ──────────────────────────────────────────────────────────────────────────────
# Compliance evaluation metrics (W9)
# ──────────────────────────────────────────────────────────────────────────────


def f1_score(precision: float, recall: float) -> float:
    """Harmonic mean of precision and recall.

    Args:
        precision: Precision in [0, 1].
        recall: Recall in [0, 1].

    Returns:
        F1 in [0, 1]. Returns 0.0 if both are zero.
    """
    denom = precision + recall
    if denom == 0.0:
        return 0.0
    return 2 * precision * recall / denom


def citation_accuracy(
    predicted: list[str],
    ground_truth: list[str],
    partial_match: bool = True,
) -> float:
    """Proportion of ground-truth article citations found in predictions.

    Uses substring containment for partial_match (e.g. "의료법 제56조" matches
    "의료법 제56조 제2항 제1호"), since LLMs often cite at different granularity.

    Args:
        predicted: Citation strings from the agent's findings.
        ground_truth: Known correct citation strings for the item.
        partial_match: If True, check substring containment (default True).

    Returns:
        Accuracy in [0, 1]. Returns 1.0 if ground_truth is empty.
    """
    if not ground_truth:
        return 1.0
    if not predicted:
        return 0.0

    hits = 0
    for gt in ground_truth:
        for pred in predicted:
            if partial_match:
                if gt in pred or pred in gt:
                    hits += 1
                    break
            else:
                if gt == pred:
                    hits += 1
                    break

    return hits / len(ground_truth)


def false_positive_rate(fp: int, tn: int) -> float:
    """Rate of clean ads incorrectly flagged as violations.

    FPR = FP / (FP + TN)

    Args:
        fp: Number of false positives (clean ads flagged as violations).
        tn: Number of true negatives (clean ads correctly passed).

    Returns:
        FPR in [0, 1]. Returns 0.0 if no actual negatives exist.
    """
    denom = fp + tn
    if denom == 0:
        return 0.0
    return fp / denom


def percentile(values: list[float], p: float) -> float:
    """Compute the p-th percentile of a list of values.

    Args:
        values: Non-empty list of numeric values.
        p: Percentile in [0, 100].

    Returns:
        Interpolated p-th percentile. Returns 0.0 for empty list.
    """
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    rank = (p / 100.0) * (n - 1)
    lower = int(rank)
    upper = min(lower + 1, n - 1)
    frac = rank - lower
    return sorted_vals[lower] + frac * (sorted_vals[upper] - sorted_vals[lower])
