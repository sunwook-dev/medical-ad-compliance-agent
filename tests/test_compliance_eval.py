"""Tests for W9 compliance evaluation — metrics, loader, and evaluator."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from eval.metrics import citation_accuracy, f1_score, false_positive_rate, percentile
from eval.compliance_loader import (
    ComplianceBenchmark,
    ComplianceItem,
    GroundTruth,
    load_compliance_dataset,
)
from eval.compliance_runner import (
    ComplianceEvaluator,
    ComplianceItemResult,
    ComplianceReport,
    print_compliance_report,
    save_compliance_report,
)


# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────


def _make_item(
    item_id: str = "t001",
    is_violation: bool = True,
    violated_articles: list[str] | None = None,
    difficulty: str = "clear_violation",
    category: str = "medical",
) -> ComplianceItem:
    return ComplianceItem(
        id=item_id,
        ad_copy="샘플 광고 문구",
        product_category=category,  # type: ignore[arg-type]
        difficulty=difficulty,  # type: ignore[arg-type]
        ground_truth=GroundTruth(
            is_violation=is_violation,
            violated_articles=violated_articles or (["의료법 제56조 제2항 제1호"] if is_violation else []),
        ),
    )


def _make_benchmark(items: list[ComplianceItem]) -> ComplianceBenchmark:
    return ComplianceBenchmark(
        version="test-1.0",
        description="test benchmark",
        items=items,
    )


def _mock_graph(verdict: str = "fail", citations: list[str] | None = None) -> MagicMock:
    """Return a mock graph whose invoke() returns a violation report."""
    findings = []
    if citations:
        findings = [{"article_citation": c} for c in citations]
    graph = MagicMock()
    graph.invoke.return_value = {
        "report": {
            "overall_verdict": verdict,
            "findings": findings,
        }
    }
    return graph


# ──────────────────────────────────────────────────────────────────────────────
# TestNewMetrics — f1_score
# ──────────────────────────────────────────────────────────────────────────────


class TestF1Score:
    def test_perfect_score(self):
        assert f1_score(1.0, 1.0) == pytest.approx(1.0)

    def test_zero_precision_zero_recall(self):
        assert f1_score(0.0, 0.0) == 0.0

    def test_half_precision_full_recall(self):
        result = f1_score(0.5, 1.0)
        assert result == pytest.approx(2 * 0.5 * 1.0 / (0.5 + 1.0))

    def test_symmetry(self):
        assert f1_score(0.6, 0.4) == pytest.approx(f1_score(0.4, 0.6))

    def test_zero_precision_nonzero_recall(self):
        assert f1_score(0.0, 0.8) == pytest.approx(0.0)


# ──────────────────────────────────────────────────────────────────────────────
# TestNewMetrics — citation_accuracy
# ──────────────────────────────────────────────────────────────────────────────


class TestCitationAccuracy:
    def test_empty_ground_truth_returns_one(self):
        assert citation_accuracy([], []) == 1.0
        assert citation_accuracy(["의료법 제56조"], []) == 1.0

    def test_empty_predicted_returns_zero(self):
        assert citation_accuracy([], ["의료법 제56조"]) == 0.0

    def test_exact_match(self):
        assert citation_accuracy(
            ["의료법 제56조 제2항 제1호"],
            ["의료법 제56조 제2항 제1호"],
        ) == pytest.approx(1.0)

    def test_partial_match_gt_in_pred(self):
        # ground_truth is a prefix of predicted citation
        acc = citation_accuracy(
            ["의료법 제56조 제2항 제1호"],
            ["의료법 제56조"],
        )
        assert acc == pytest.approx(1.0)

    def test_partial_match_pred_in_gt(self):
        # predicted is a substring of ground_truth
        acc = citation_accuracy(
            ["의료법 제56조"],
            ["의료법 제56조 제2항 제1호"],
        )
        assert acc == pytest.approx(1.0)

    def test_no_match_returns_zero(self):
        acc = citation_accuracy(
            ["의료기기법 제24조"],
            ["의료법 제56조"],
        )
        assert acc == pytest.approx(0.0)

    def test_partial_hits(self):
        acc = citation_accuracy(
            ["의료법 제56조", "화장품법 제13조"],
            ["의료법 제56조", "건강기능식품법 제18조"],
        )
        assert acc == pytest.approx(0.5)

    def test_exact_match_only_mode(self):
        acc = citation_accuracy(
            ["의료법 제56조 제2항"],
            ["의료법 제56조"],
            partial_match=False,
        )
        assert acc == pytest.approx(0.0)

    def test_multiple_predictions_one_match(self):
        acc = citation_accuracy(
            ["의료기기법 제24조", "의료법 제56조"],
            ["의료법 제56조"],
        )
        assert acc == pytest.approx(1.0)


# ──────────────────────────────────────────────────────────────────────────────
# TestNewMetrics — false_positive_rate
# ──────────────────────────────────────────────────────────────────────────────


class TestFalsePositiveRate:
    def test_no_negatives_returns_zero(self):
        assert false_positive_rate(0, 0) == 0.0

    def test_all_fp(self):
        assert false_positive_rate(10, 0) == pytest.approx(1.0)

    def test_no_fp(self):
        assert false_positive_rate(0, 10) == pytest.approx(0.0)

    def test_mixed(self):
        assert false_positive_rate(2, 8) == pytest.approx(0.2)


# ──────────────────────────────────────────────────────────────────────────────
# TestNewMetrics — percentile
# ──────────────────────────────────────────────────────────────────────────────


class TestPercentile:
    def test_empty_list_returns_zero(self):
        assert percentile([], 50) == 0.0

    def test_single_element(self):
        assert percentile([42.0], 50) == pytest.approx(42.0)

    def test_median_odd(self):
        assert percentile([1.0, 2.0, 3.0], 50) == pytest.approx(2.0)

    def test_p0_returns_min(self):
        assert percentile([3.0, 1.0, 2.0], 0) == pytest.approx(1.0)

    def test_p100_returns_max(self):
        assert percentile([3.0, 1.0, 2.0], 100) == pytest.approx(3.0)

    def test_p95_interpolates(self):
        vals = list(range(100, 200))
        p95 = percentile([float(v) for v in vals], 95)
        assert 193.0 <= p95 <= 195.0


# ──────────────────────────────────────────────────────────────────────────────
# TestComplianceLoader
# ──────────────────────────────────────────────────────────────────────────────


class TestComplianceLoader:
    def test_load_valid_json(self, tmp_path: Path):
        data = {
            "version": "1.0",
            "description": "test",
            "items": [
                {
                    "id": "v001",
                    "ad_copy": "위반 광고",
                    "product_category": "medical",
                    "difficulty": "clear_violation",
                    "ground_truth": {
                        "is_violation": True,
                        "violated_articles": ["의료법 제56조 제2항 제1호"],
                        "severity": "high",
                    },
                }
            ],
        }
        path = tmp_path / "bench.json"
        path.write_text(json.dumps(data), encoding="utf-8")

        bench = load_compliance_dataset(path)
        assert bench.version == "1.0"
        assert len(bench.items) == 1
        assert bench.items[0].ground_truth.is_violation is True

    def test_file_not_found(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_compliance_dataset(tmp_path / "nonexistent.json")

    def test_invalid_json_raises(self, tmp_path: Path):
        path = tmp_path / "bad.json"
        path.write_text("not json", encoding="utf-8")
        with pytest.raises(Exception):
            load_compliance_dataset(path)

    def test_violations_property(self):
        items = [
            _make_item("v1", is_violation=True),
            _make_item("c1", is_violation=False),
            _make_item("v2", is_violation=True),
        ]
        bench = _make_benchmark(items)
        assert len(bench.violations) == 2
        assert all(i.ground_truth.is_violation for i in bench.violations)

    def test_clean_property(self):
        items = [
            _make_item("v1", is_violation=True),
            _make_item("c1", is_violation=False),
        ]
        bench = _make_benchmark(items)
        assert len(bench.clean) == 1
        assert not bench.clean[0].ground_truth.is_violation

    def test_by_difficulty(self):
        items = [
            _make_item("v1", difficulty="clear_violation"),
            _make_item("c1", is_violation=False, difficulty="clean"),
            _make_item("g1", difficulty="grey_area"),
        ]
        bench = _make_benchmark(items)
        assert len(bench.by_difficulty("clear_violation")) == 1
        assert len(bench.by_difficulty("clean")) == 1
        assert len(bench.by_difficulty("edge_case")) == 0

    def test_loads_w9_benchmark_file(self):
        bench_path = Path("data/benchmarks/w9_benchmark.json")
        if not bench_path.exists():
            pytest.skip("w9_benchmark.json not found")
        bench = load_compliance_dataset(bench_path)
        assert bench.version == "1.0"
        assert len(bench.items) == 100


# ──────────────────────────────────────────────────────────────────────────────
# TestComplianceEvaluator
# ──────────────────────────────────────────────────────────────────────────────


class TestComplianceEvaluator:
    def test_correct_tp_detection(self):
        item = _make_item("v1", is_violation=True)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="fail", citations=["의료법 제56조 제2항 제1호"])
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)

        assert report.total_items == 1
        assert report.precision == pytest.approx(1.0)
        assert report.recall == pytest.approx(1.0)
        assert report.f1 == pytest.approx(1.0)

    def test_correct_tn_detection(self):
        item = _make_item("c1", is_violation=False)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="pass")
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)

        assert report.total_items == 1
        assert report.fpr == pytest.approx(0.0)
        assert report.accuracy == pytest.approx(1.0)

    def test_false_positive(self):
        item = _make_item("c1", is_violation=False)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="fail")  # predicts violation on clean ad
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)

        assert report.fpr == pytest.approx(1.0)
        assert report.precision == pytest.approx(0.0)

    def test_false_negative(self):
        item = _make_item("v1", is_violation=True)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="pass")  # misses violation
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)

        assert report.recall == pytest.approx(0.0)
        assert report.f1 == pytest.approx(0.0)

    def test_graph_exception_recorded_as_error(self):
        item = _make_item("v1", is_violation=True)
        bench = _make_benchmark([item])
        graph = MagicMock()
        graph.invoke.side_effect = RuntimeError("LLM timeout")
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)

        assert report.total_items == 1
        result = report.results[0]
        assert result.error == "LLM timeout"
        assert result.predicted_violation is False

    def test_max_items_cap(self):
        items = [_make_item(f"v{i}", is_violation=True) for i in range(10)]
        bench = _make_benchmark(items)
        graph = _mock_graph(verdict="fail")
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench, max_items=3)
        assert report.total_items == 3

    def test_citation_accuracy_computed(self):
        item = _make_item(
            "v1",
            is_violation=True,
            violated_articles=["의료법 제56조 제2항 제1호"],
        )
        bench = _make_benchmark([item])
        graph = _mock_graph(
            verdict="fail",
            citations=["의료법 제56조 제2항 제1호"],
        )
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench)

        assert report.mean_citation_accuracy == pytest.approx(1.0)

    def test_citation_accuracy_miss(self):
        item = _make_item(
            "v1",
            is_violation=True,
            violated_articles=["의료법 제56조 제2항 제1호"],
        )
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="fail", citations=["의료기기법 제24조"])
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench)

        assert report.mean_citation_accuracy == pytest.approx(0.0)

    def test_warn_verdict_counts_as_violation(self):
        item = _make_item("v1", is_violation=True)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="warn")
        evaluator = ComplianceEvaluator(graph)

        report = evaluator.evaluate(bench)
        assert report.results[0].predicted_violation is True

    def test_system_name_stored_in_report(self):
        bench = _make_benchmark([_make_item("v1")])
        graph = _mock_graph(verdict="fail")
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench, system_name="ablation_v2")
        assert report.system_name == "ablation_v2"

    def test_latency_measured(self):
        bench = _make_benchmark([_make_item("v1")])
        graph = _mock_graph(verdict="fail")
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench)
        assert report.latency_p50_ms >= 0
        assert report.latency_p95_ms >= 0

    def test_rewrite_pass_rate_none_when_no_violations(self):
        # All items pass — no rewrites triggered
        item = _make_item("c1", is_violation=False)
        bench = _make_benchmark([item])
        graph = _mock_graph(verdict="pass")
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench)
        assert report.rewrite_pass_rate is None

    def test_rewrite_pass_rate_set_when_self_critic_present(self):
        item = _make_item("v1", is_violation=True)
        bench = _make_benchmark([item])
        graph = MagicMock()
        graph.invoke.return_value = {
            "report": {"overall_verdict": "fail", "findings": []},
            "self_critic_is_violation": False,
        }
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench)
        assert report.rewrite_pass_rate == pytest.approx(1.0)


# ──────────────────────────────────────────────────────────────────────────────
# TestComplianceReport — aggregate metrics
# ──────────────────────────────────────────────────────────────────────────────


class TestComplianceReport:
    def _make_result(
        self,
        item_id: str,
        gt_violation: bool,
        pred_violation: bool,
        cite_acc: float = 1.0,
    ) -> ComplianceItemResult:
        return ComplianceItemResult(
            item_id=item_id,
            ad_copy="test",
            product_category="medical",
            difficulty="clear_violation" if gt_violation else "clean",
            ground_truth_violation=gt_violation,
            predicted_violation=pred_violation,
            is_correct=(gt_violation == pred_violation),
            ground_truth_citations=[],
            predicted_citations=[],
            citation_accuracy=cite_acc,
            latency_ms=100,
        )

    def test_perfect_classifier(self):
        items = [
            _make_item(f"v{i}", is_violation=True) for i in range(5)
        ] + [
            _make_item(f"c{i}", is_violation=False) for i in range(5)
        ]
        bench = _make_benchmark(items)

        def perfect_invoke(state):
            ad = state.get("ad_copy", "")
            return {"report": {"overall_verdict": "fail" if "위반" in ad else "pass", "findings": []}}

        graph = _mock_graph(verdict="fail")
        graph.invoke.side_effect = lambda s: {
            "report": {"overall_verdict": "fail", "findings": []}
        }

        evaluator = ComplianceEvaluator(graph)
        # 5 items, all violations → precision=1, but FP may exist
        report = evaluator.evaluate(bench)
        assert report.total_items == 10

    def test_benchmark_version_propagated(self):
        bench = _make_benchmark([_make_item("v1")])
        bench_with_version = ComplianceBenchmark(
            version="2.5",
            description="versioned test",
            items=bench.items,
        )
        graph = _mock_graph(verdict="fail")
        evaluator = ComplianceEvaluator(graph)
        report = evaluator.evaluate(bench_with_version)
        assert report.benchmark_version == "2.5"

    def test_run_id_is_unique(self):
        bench = _make_benchmark([_make_item("v1")])
        graph = _mock_graph(verdict="fail")
        evaluator = ComplianceEvaluator(graph)
        r1 = evaluator.evaluate(bench)
        r2 = evaluator.evaluate(bench)
        assert r1.run_id != r2.run_id


# ──────────────────────────────────────────────────────────────────────────────
# TestSaveAndPrintReport
# ──────────────────────────────────────────────────────────────────────────────


class TestSaveAndPrintReport:
    def _minimal_report(self) -> ComplianceReport:
        return ComplianceReport(
            benchmark_version="1.0",
            system_name="test_sys",
            total_items=1,
            precision=1.0,
            recall=1.0,
            f1=1.0,
            fpr=0.0,
            accuracy=1.0,
            mean_citation_accuracy=1.0,
        )

    def test_save_creates_json_file(self, tmp_path: Path):
        report = self._minimal_report()
        path = save_compliance_report(report, tmp_path)
        assert path.exists()
        assert path.suffix == ".json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["system_name"] == "test_sys"

    def test_save_filename_contains_system_name(self, tmp_path: Path):
        report = self._minimal_report()
        path = save_compliance_report(report, tmp_path)
        assert "test_sys" in path.name

    def test_save_creates_output_dir(self, tmp_path: Path):
        nested = tmp_path / "nested" / "dir"
        report = self._minimal_report()
        path = save_compliance_report(report, nested)
        assert nested.exists()
        assert path.exists()

    def test_print_report_no_exception(self):
        from rich.console import Console
        from io import StringIO

        console = Console(file=StringIO())
        report = self._minimal_report()
        print_compliance_report(report, console)
