"""Compliance agent evaluator for W9 benchmark."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from eval.compliance_loader import ComplianceBenchmark, ComplianceItem
from eval.metrics import (
    citation_accuracy,
    f1_score,
    false_positive_rate,
    mean_metric,
    percentile,
)


class ComplianceItemResult(BaseModel):
    """Per-item evaluation result."""

    item_id: str
    ad_copy: str
    product_category: str
    difficulty: str
    ground_truth_violation: bool
    predicted_violation: bool
    is_correct: bool
    ground_truth_citations: list[str]
    predicted_citations: list[str]
    citation_accuracy: float
    rewrite_passed: bool | None = None
    latency_ms: int = 0
    error: str | None = None


class ComplianceReport(BaseModel):
    """Aggregate evaluation report for one system."""

    benchmark_version: str
    system_name: str
    total_items: int
    precision: float
    recall: float
    f1: float
    fpr: float
    accuracy: float
    mean_citation_accuracy: float
    rewrite_pass_rate: float | None = None
    latency_p50_ms: float = 0.0
    latency_p95_ms: float = 0.0
    results: list[ComplianceItemResult] = Field(default_factory=list)
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ComplianceEvaluator:
    """Runs the compliance agent on a benchmark and computes metrics.

    Args:
        graph: Compiled LangGraph. Must have an ``invoke(state_dict)`` method.
            Injected for testability — pass a mock in tests.
    """

    def __init__(self, graph: Any) -> None:
        self.graph = graph

    def evaluate(
        self,
        benchmark: ComplianceBenchmark,
        system_name: str = "full_system",
        max_items: int | None = None,
    ) -> ComplianceReport:
        """Run evaluation on all (or up to max_items) benchmark items.

        Args:
            benchmark: Loaded compliance benchmark.
            system_name: Label for this system configuration.
            max_items: Optional cap on number of items evaluated.

        Returns:
            ComplianceReport with per-item results and aggregate metrics.
        """
        items = benchmark.items[:max_items] if max_items else benchmark.items
        results = [self._evaluate_item(item) for item in items]
        return self._build_report(results, benchmark.version, system_name)

    def _evaluate_item(self, item: ComplianceItem) -> ComplianceItemResult:
        start = time.monotonic()
        error: str | None = None
        predicted_violation = False
        predicted_citations: list[str] = []
        rewrite_passed: bool | None = None

        try:
            state = self.graph.invoke(
                {
                    "ad_copy": item.ad_copy,
                    "product_category": item.product_category,
                }
            )
            report = state.get("report", {})
            verdict = report.get("overall_verdict", "pass")
            predicted_violation = verdict in ("warn", "fail")

            findings = report.get("findings", [])
            predicted_citations = [
                f.get("article_citation", "") for f in findings if f.get("article_citation")
            ]

            if predicted_violation:
                self_critic_result = state.get("self_critic_is_violation")
                if self_critic_result is not None:
                    rewrite_passed = not self_critic_result

        except Exception as e:
            error = str(e)

        latency_ms = int((time.monotonic() - start) * 1000)
        gt = item.ground_truth

        cite_acc = citation_accuracy(
            predicted=predicted_citations,
            ground_truth=gt.violated_articles,
        )

        return ComplianceItemResult(
            item_id=item.id,
            ad_copy=item.ad_copy,
            product_category=item.product_category,
            difficulty=item.difficulty,
            ground_truth_violation=gt.is_violation,
            predicted_violation=predicted_violation,
            is_correct=(predicted_violation == gt.is_violation),
            ground_truth_citations=gt.violated_articles,
            predicted_citations=predicted_citations,
            citation_accuracy=cite_acc,
            rewrite_passed=rewrite_passed,
            latency_ms=latency_ms,
            error=error,
        )

    def _build_report(
        self,
        results: list[ComplianceItemResult],
        benchmark_version: str,
        system_name: str,
    ) -> ComplianceReport:
        tp = sum(1 for r in results if r.ground_truth_violation and r.predicted_violation)
        fp = sum(1 for r in results if not r.ground_truth_violation and r.predicted_violation)
        fn = sum(1 for r in results if r.ground_truth_violation and not r.predicted_violation)
        tn = sum(1 for r in results if not r.ground_truth_violation and not r.predicted_violation)

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = f1_score(prec, rec)
        fpr = false_positive_rate(fp, tn)
        accuracy = (tp + tn) / len(results) if results else 0.0

        mean_cite_acc = mean_metric([r.citation_accuracy for r in results if r.ground_truth_violation])

        rewrite_results = [r.rewrite_passed for r in results if r.rewrite_passed is not None]
        rewrite_pass_rate = mean_metric([float(v) for v in rewrite_results]) if rewrite_results else None

        latencies = [float(r.latency_ms) for r in results]
        p50 = percentile(latencies, 50)
        p95 = percentile(latencies, 95)

        return ComplianceReport(
            benchmark_version=benchmark_version,
            system_name=system_name,
            total_items=len(results),
            precision=prec,
            recall=rec,
            f1=f1,
            fpr=fpr,
            accuracy=accuracy,
            mean_citation_accuracy=mean_cite_acc,
            rewrite_pass_rate=rewrite_pass_rate,
            latency_p50_ms=p50,
            latency_p95_ms=p95,
            results=results,
        )


def save_compliance_report(report: ComplianceReport, output_dir: str | Path) -> Path:
    """Serialize compliance report to JSON.

    Args:
        report: ComplianceReport to save.
        output_dir: Directory for the output file.

    Returns:
        Path to the saved JSON file.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = out / f"compliance_{report.system_name}_{ts}.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def print_compliance_report(report: ComplianceReport, console: Any) -> None:
    """Print a compliance report to a Rich console.

    Args:
        report: ComplianceReport to display.
        console: rich.console.Console instance.
    """
    from rich.table import Table

    console.print(f"\n[bold]System: {report.system_name}[/bold] | {report.total_items} items\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", justify="right")

    table.add_row("Precision", f"{report.precision:.3f}")
    table.add_row("Recall", f"{report.recall:.3f}")
    table.add_row("F1", f"[bold]{report.f1:.3f}[/bold]")
    table.add_row("FPR", f"{report.fpr:.3f}")
    table.add_row("Accuracy", f"{report.accuracy:.3f}")
    table.add_row("Citation Accuracy", f"{report.mean_citation_accuracy:.3f}")
    if report.rewrite_pass_rate is not None:
        table.add_row("Rewrite Pass Rate", f"{report.rewrite_pass_rate:.3f}")
    table.add_row("Latency p50 (ms)", f"{report.latency_p50_ms:.0f}")
    table.add_row("Latency p95 (ms)", f"{report.latency_p95_ms:.0f}")

    console.print(table)
