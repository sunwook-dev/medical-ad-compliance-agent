"""Unit tests for LangGraph agent nodes, state, and graph."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from medmkt.agents.graph import build_graph
from medmkt.agents.nodes import (
    LLMClient,
    RetrieverProtocol,
    AnalysisResult,
    build_report,
    make_analyze_node,
    make_retrieve_node,
    make_rewrite_node,
    should_rewrite,
)
from medmkt.agents.prompts import format_law_context, format_violations_summary
from medmkt.agents.state import AgentState
from medmkt.schemas.regulation import ViolationFinding


# ===== Fixtures =====


@pytest.fixture
def sample_violation_finding() -> ViolationFinding:
    return ViolationFinding(
        span="100% 완치 보장",
        article_citation="의료법 제56조 제2항 제1호",
        severity="high",
        rationale="허가받지 않은 신의료기술 과장 광고",
        suggested_fix="치료에 도움이 될 수 있습니다",
    )


@pytest.fixture
def sample_nodes_dict() -> list[dict]:
    return [
        {
            "text": "의료법 제56조 (의료광고의 금지 등)",
            "metadata": {
                "law_name": "의료법",
                "article_no": "제56조",
                "citation": "의료법 제56조",
                "granularity": "article",
            },
            "score": 0.95,
        }
    ]


@pytest.fixture
def mock_retriever() -> MagicMock:
    return MagicMock(spec=RetrieverProtocol)


@pytest.fixture
def mock_llm() -> MagicMock:
    mock = MagicMock(spec=LLMClient)
    mock.with_structured_output.return_value = mock
    return mock


# ===== TestAgentState =====


class TestAgentState:
    """State TypedDict validation tests."""

    def test_state_accepts_ad_copy(self):
        """Minimal state with ad_copy."""
        state: AgentState = {"ad_copy": "100% 완치 보장"}
        assert state["ad_copy"] == "100% 완치 보장"

    def test_state_total_false_allows_partial(self):
        """total=False allows omitting optional keys."""
        state: AgentState = {"ad_copy": "test", "is_violation": True}
        assert "retrieved_nodes" not in state


# ===== TestPrompts =====


class TestPrompts:
    """Prompt format function tests."""

    def test_format_law_context_empty_nodes(self):
        """Empty nodes returns placeholder."""
        result = format_law_context([])
        assert result == "(법령 조항 없음)"

    def test_format_law_context_includes_citation(self, sample_nodes_dict):
        """Citation is included in output."""
        result = format_law_context(sample_nodes_dict)
        assert "의료법 제56조" in result

    def test_format_law_context_includes_score(self, sample_nodes_dict):
        """Score is formatted correctly."""
        result = format_law_context(sample_nodes_dict)
        assert "0.950" in result

    def test_format_violations_summary_empty(self):
        """Empty violations returns placeholder."""
        result = format_violations_summary([])
        assert result == "(위반 항목 없음)"


# ===== TestRetrieveNode =====


class TestRetrieveNode:
    """Tests for retrieve node function."""

    def test_retrieve_node_calls_retriever(self, mock_retriever, sample_nodes_dict):
        """Retrieve node calls retriever.retrieve."""
        node_obj = MagicMock()
        node_obj.node.text = sample_nodes_dict[0]["text"]
        node_obj.node.metadata = sample_nodes_dict[0]["metadata"]
        node_obj.score = 0.95
        mock_retriever.retrieve.return_value = [node_obj]

        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({"ad_copy": "test query"})

        mock_retriever.retrieve.assert_called_once_with(
            query="test query", top_k=10, filters=None
        )
        assert "retrieved_nodes" in result

    def test_retrieve_node_returns_dict_format(self, mock_retriever):
        """Retrieved nodes are serialized to dicts."""
        node_obj = MagicMock()
        node_obj.node.text = "법령 텍스트"
        node_obj.node.metadata = {"citation": "법 제1조"}
        node_obj.score = 0.9
        mock_retriever.retrieve.return_value = [node_obj]

        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({"ad_copy": "test"})

        assert isinstance(result["retrieved_nodes"], list)
        assert "text" in result["retrieved_nodes"][0]
        assert "metadata" in result["retrieved_nodes"][0]
        assert "score" in result["retrieved_nodes"][0]

    def test_retrieve_node_on_exception(self, mock_retriever):
        """Exception in retriever sets error."""
        mock_retriever.retrieve.side_effect = RuntimeError("Connection error")

        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({"ad_copy": "test"})

        assert "error" in result
        assert "검색 실패" in result["error"]

    def test_retrieve_node_empty_ad_copy(self, mock_retriever):
        """Empty ad_copy returns error."""
        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({})

        assert result.get("error") == "광고 문구가 없습니다"
        mock_retriever.retrieve.assert_not_called()


# ===== TestAnalyzeNode =====


class TestAnalyzeNode:
    """Tests for analyze node function."""

    def test_analyze_node_calls_llm_with_structured_output(self, mock_llm, sample_nodes_dict):
        """Analyze calls llm.with_structured_output."""
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "안전한 문구", "retrieved_nodes": sample_nodes_dict})

        mock_llm.with_structured_output.assert_called_once()

    def test_analyze_node_returns_is_violation_true(self, mock_llm, sample_nodes_dict, sample_violation_finding):
        """LLM violation response sets is_violation=True."""
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=True,
            overall_verdict="fail",
            violations=[sample_violation_finding],
        )

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "위반 문구", "retrieved_nodes": sample_nodes_dict})

        assert result["is_violation"] is True
        assert len(result["violations"]) == 1

    def test_analyze_node_returns_is_violation_false(self, mock_llm, sample_nodes_dict):
        """LLM clean response sets is_violation=False."""
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "안전", "retrieved_nodes": sample_nodes_dict})

        assert result["is_violation"] is False
        assert len(result.get("violations", [])) == 0

    def test_analyze_node_skips_on_error_state(self, mock_llm):
        """Analyze skips if error is already set."""
        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "test", "error": "previous error"})

        assert result == {}
        mock_llm.with_structured_output.assert_not_called()

    def test_analyze_node_on_exception(self, mock_llm, sample_nodes_dict):
        """Exception in LLM sets error."""
        mock_llm.invoke.side_effect = ValueError("LLM error")

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "test", "retrieved_nodes": sample_nodes_dict})

        assert "error" in result
        assert "분석 실패" in result["error"]


# ===== TestRewriteNode =====


class TestRewriteNode:
    """Tests for rewrite node function."""

    def test_rewrite_node_calls_llm(self, mock_llm, sample_violation_finding):
        """Rewrite calls llm.invoke."""
        mock_response = MagicMock()
        mock_response.content = "수정된 문구"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        mock_llm.invoke.assert_called_once()
        assert result["rewritten_copy"] == "수정된 문구"

    def test_rewrite_node_strips_whitespace(self, mock_llm, sample_violation_finding):
        """Rewritten copy is stripped of whitespace."""
        mock_response = MagicMock()
        mock_response.content = "  수정 문구  \n"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        assert result["rewritten_copy"] == "수정 문구"

    def test_rewrite_node_on_exception(self, mock_llm, sample_violation_finding):
        """Exception sets error."""
        mock_llm.invoke.side_effect = RuntimeError("LLM failed")

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        assert "error" in result
        assert "재작성 실패" in result["error"]


# ===== TestShouldRewrite =====


class TestShouldRewrite:
    """Tests for routing function."""

    def test_should_rewrite_on_violation(self):
        """Violation → 'rewrite'."""
        state: AgentState = {"is_violation": True}
        assert should_rewrite(state) == "rewrite"

    def test_should_rewrite_on_clean(self):
        """No violation → 'build_report'."""
        state: AgentState = {"is_violation": False}
        assert should_rewrite(state) == "build_report"

    def test_should_rewrite_on_error(self):
        """Error state → 'build_report'."""
        state: AgentState = {"error": "some error"}
        assert should_rewrite(state) == "build_report"


# ===== TestBuildReport =====


class TestBuildReport:
    """Tests for report building function."""

    def test_build_report_creates_report(self, sample_violation_finding):
        """Build report creates ViolationReport."""
        state: AgentState = {
            "ad_copy": "광고",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "model_used": "test-model",
        }

        result = build_report(state)
        assert "report" in result
        report = result["report"]
        assert report["copy"] == "광고"

    def test_build_report_verdict_pass(self):
        """No violations → PASS."""
        state: AgentState = {
            "ad_copy": "안전",
            "product_category": "medical",
            "violations": [],
            "is_violation": False,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["overall_verdict"] == "pass"

    def test_build_report_verdict_fail_on_high_severity(self, sample_violation_finding):
        """High severity violation → FAIL."""
        state: AgentState = {
            "ad_copy": "위반",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["overall_verdict"] == "fail"

    def test_build_report_includes_rewritten_copy(self, sample_violation_finding):
        """Rewritten copy is included if present."""
        state: AgentState = {
            "ad_copy": "원본",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "rewritten_copy": "수정됨",
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["rewritten_copy"] == "수정됨"


# ===== TestGraphIntegration =====


class TestGraphIntegration:
    """End-to-end graph integration tests."""

    def test_graph_end_to_end_violation(self, mock_retriever, mock_llm, sample_violation_finding):
        """Full graph execution with violation."""
        # Setup retriever
        node_obj = MagicMock()
        node_obj.node.text = "법령"
        node_obj.node.metadata = {"citation": "법 제1조"}
        node_obj.score = 0.9
        mock_retriever.retrieve.return_value = [node_obj]

        # Setup analyze
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=True,
            overall_verdict="fail",
            violations=[sample_violation_finding],
        )

        # Setup rewrite
        mock_response = MagicMock()
        mock_response.content = "수정된 문구"
        mock_llm.invoke.side_effect = [
            AnalysisResult(
                is_violation=True,
                overall_verdict="fail",
                violations=[sample_violation_finding],
            ),
            mock_response,
        ]

        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        result = graph.invoke({"ad_copy": "100% 완치 보장"})

        assert result["is_violation"] is True
        assert result["rewritten_copy"] == "수정된 문구"
        assert len(result["violations"]) == 1

    def test_graph_end_to_end_clean(self, mock_retriever, mock_llm):
        """Full graph execution without violations."""
        node_obj = MagicMock()
        node_obj.node.text = "법령"
        node_obj.node.metadata = {"citation": "법 제1조"}
        node_obj.score = 0.9
        mock_retriever.retrieve.return_value = [node_obj]

        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False,
            overall_verdict="pass",
            violations=[],
        )

        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        result = graph.invoke({"ad_copy": "안전한 문구"})

        assert result["is_violation"] is False
        assert result.get("rewritten_copy") is None
        assert result["report"]["overall_verdict"] == "pass"

    def test_graph_produces_report(self, mock_retriever, mock_llm):
        """Graph produces final report."""
        node_obj = MagicMock()
        node_obj.node.text = "법령"
        node_obj.node.metadata = {"citation": "법 제1조"}
        node_obj.score = 0.9
        mock_retriever.retrieve.return_value = [node_obj]

        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False,
            overall_verdict="pass",
            violations=[],
        )

        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        result = graph.invoke({"ad_copy": "test", "product_category": "medical"})

        assert "report" in result
        assert "copy" in result["report"]
        assert "overall_verdict" in result["report"]

    def test_graph_handles_retriever_error(self, mock_retriever, mock_llm):
        """Graph handles retriever exceptions gracefully."""
        mock_retriever.retrieve.side_effect = RuntimeError("Retriever error")

        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        result = graph.invoke({"ad_copy": "test"})

        # Should still produce a report despite error
        assert "report" in result or "error" in result

    def test_graph_compiles(self, mock_retriever, mock_llm):
        """Graph compiles without errors."""
        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        assert graph is not None
        assert hasattr(graph, "invoke")
