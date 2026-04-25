"""Unit tests for LangGraph agent nodes, state, and graph."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

import json

from medmkt.agents.graph import build_graph
from medmkt.agents.nodes import (
    LLMClient,
    RetrieverProtocol,
    AnalysisResult,
    ClassificationResult,
    _MAX_REWRITES,
    build_report,
    make_analyze_node,
    make_classify_node,
    make_retrieve_node,
    make_rewrite_node,
    make_self_critic_node,
    should_retry_rewrite,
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
def sample_low_severity_finding() -> ViolationFinding:
    return ViolationFinding(
        span="최고의 병원",
        article_citation="의료법 제56조 제2항 제3호",
        severity="low",
        rationale="타 의료기관과의 비교 표현",
        suggested_fix="전문적인 의료 서비스",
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


@pytest.fixture
def mock_retriever_with_node(sample_nodes_dict) -> MagicMock:
    """Retriever that returns one node object."""
    mock = MagicMock(spec=RetrieverProtocol)
    node_obj = MagicMock()
    node_obj.node.text = sample_nodes_dict[0]["text"]
    node_obj.node.metadata = sample_nodes_dict[0]["metadata"]
    node_obj.score = 0.95
    mock.retrieve.return_value = [node_obj]
    return mock


# ===== TestAgentState =====


class TestAgentState:
    """State TypedDict validation tests."""

    def test_state_accepts_ad_copy(self):
        state: AgentState = {"ad_copy": "100% 완치 보장"}
        assert state["ad_copy"] == "100% 완치 보장"

    def test_state_total_false_allows_partial(self):
        state: AgentState = {"ad_copy": "test", "is_violation": True}
        assert "retrieved_nodes" not in state

    def test_state_accepts_w6_fields(self):
        state: AgentState = {
            "rewrite_attempts": 2,
            "self_critic_is_violation": True,
            "self_critic_violations": [],
        }
        assert state["rewrite_attempts"] == 2


# ===== TestPrompts =====


class TestPrompts:
    """Prompt format function tests."""

    def test_format_law_context_empty_nodes(self):
        result = format_law_context([])
        assert result == "(법령 조항 없음)"

    def test_format_law_context_includes_citation(self, sample_nodes_dict):
        result = format_law_context(sample_nodes_dict)
        assert "의료법 제56조" in result

    def test_format_law_context_includes_score(self, sample_nodes_dict):
        result = format_law_context(sample_nodes_dict)
        assert "0.950" in result

    def test_format_violations_summary_empty(self):
        result = format_violations_summary([])
        assert result == "(위반 항목 없음)"


# ===== TestRetrieveNode =====


class TestRetrieveNode:
    """Tests for retrieve node function."""

    def test_retrieve_node_calls_retriever(self, mock_retriever, sample_nodes_dict):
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
        mock_retriever.retrieve.side_effect = RuntimeError("Connection error")

        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({"ad_copy": "test"})

        assert "error" in result
        assert "검색 실패" in result["error"]

    def test_retrieve_node_empty_ad_copy(self, mock_retriever):
        retrieve_fn = make_retrieve_node(mock_retriever)
        result = retrieve_fn({})

        assert result.get("error") == "광고 문구가 없습니다"
        mock_retriever.retrieve.assert_not_called()


# ===== TestAnalyzeNode =====


class TestAnalyzeNode:
    """Tests for analyze node function."""

    def test_analyze_node_calls_llm_with_structured_output(self, mock_llm, sample_nodes_dict):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        analyze_fn = make_analyze_node(mock_llm)
        analyze_fn({"ad_copy": "안전한 문구", "retrieved_nodes": sample_nodes_dict})

        mock_llm.with_structured_output.assert_called_once()

    def test_analyze_node_returns_is_violation_true(self, mock_llm, sample_nodes_dict, sample_violation_finding):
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
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "안전", "retrieved_nodes": sample_nodes_dict})

        assert result["is_violation"] is False
        assert len(result.get("violations", [])) == 0

    def test_analyze_node_skips_on_error_state(self, mock_llm):
        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "test", "error": "previous error"})

        assert result == {}
        mock_llm.with_structured_output.assert_not_called()

    def test_analyze_node_on_exception(self, mock_llm, sample_nodes_dict):
        mock_llm.invoke.side_effect = ValueError("LLM error")

        analyze_fn = make_analyze_node(mock_llm)
        result = analyze_fn({"ad_copy": "test", "retrieved_nodes": sample_nodes_dict})

        assert "error" in result
        assert "분석 실패" in result["error"]


# ===== TestRewriteNode =====


class TestRewriteNode:
    """Tests for rewrite node function."""

    def test_rewrite_node_calls_llm(self, mock_llm, sample_violation_finding):
        mock_response = MagicMock()
        mock_response.content = "수정된 문구"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        mock_llm.invoke.assert_called_once()
        assert result["rewritten_copy"] == "수정된 문구"

    def test_rewrite_node_strips_whitespace(self, mock_llm, sample_violation_finding):
        mock_response = MagicMock()
        mock_response.content = "  수정 문구  \n"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        assert result["rewritten_copy"] == "수정 문구"

    def test_rewrite_node_increments_attempts(self, mock_llm, sample_violation_finding):
        mock_response = MagicMock()
        mock_response.content = "수정"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        assert result["rewrite_attempts"] == 1

    def test_rewrite_node_increments_attempts_on_retry(self, mock_llm, sample_violation_finding):
        mock_response = MagicMock()
        mock_response.content = "재수정"
        mock_llm.invoke.return_value = mock_response

        rewrite_fn = make_rewrite_node(mock_llm)
        state: AgentState = {
            "ad_copy": "원본",
            "rewritten_copy": "1차 수정",
            "rewrite_attempts": 1,
            "self_critic_is_violation": True,
            "self_critic_violations": [sample_violation_finding],
        }
        result = rewrite_fn(state)

        assert result["rewrite_attempts"] == 2

    def test_rewrite_node_uses_rewritten_copy_on_retry(self, mock_llm, sample_violation_finding):
        """On retry, rewrite uses previous rewritten_copy as base, not ad_copy."""
        captured_messages = []

        def capture_invoke(messages):
            captured_messages.extend(messages)
            resp = MagicMock()
            resp.content = "재수정"
            return resp

        mock_llm.invoke.side_effect = capture_invoke

        rewrite_fn = make_rewrite_node(mock_llm)
        state: AgentState = {
            "ad_copy": "ORIGINAL_UNIQUE_COPY",
            "rewritten_copy": "REWRITTEN_UNIQUE_COPY",
            "rewrite_attempts": 1,
            "self_critic_is_violation": True,
            "self_critic_violations": [sample_violation_finding],
        }
        rewrite_fn(state)

        user_msg = next(m for m in captured_messages if m["role"] == "user")
        assert "REWRITTEN_UNIQUE_COPY" in user_msg["content"]
        assert "ORIGINAL_UNIQUE_COPY" not in user_msg["content"]

    def test_rewrite_node_on_exception(self, mock_llm, sample_violation_finding):
        mock_llm.invoke.side_effect = RuntimeError("LLM failed")

        rewrite_fn = make_rewrite_node(mock_llm)
        result = rewrite_fn({"ad_copy": "원본", "violations": [sample_violation_finding]})

        assert "error" in result
        assert "재작성 실패" in result["error"]


# ===== TestSelfCriticNode =====


class TestSelfCriticNode:
    """Tests for self-critic node function (W6)."""

    def test_self_critic_detects_remaining_violation(self, mock_llm, sample_nodes_dict, sample_violation_finding):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=True,
            overall_verdict="fail",
            violations=[sample_violation_finding],
        )

        self_critic_fn = make_self_critic_node(mock_llm)
        state: AgentState = {
            "rewritten_copy": "여전히 위반적인 문구",
            "retrieved_nodes": sample_nodes_dict,
        }
        result = self_critic_fn(state)

        assert result["self_critic_is_violation"] is True
        assert len(result["self_critic_violations"]) == 1

    def test_self_critic_passes_clean_rewrite(self, mock_llm, sample_nodes_dict):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False,
            overall_verdict="pass",
            violations=[],
        )

        self_critic_fn = make_self_critic_node(mock_llm)
        state: AgentState = {
            "rewritten_copy": "규정에 맞는 수정 문구",
            "retrieved_nodes": sample_nodes_dict,
        }
        result = self_critic_fn(state)

        assert result["self_critic_is_violation"] is False
        assert result["self_critic_violations"] == []

    def test_self_critic_skips_on_error(self, mock_llm, sample_nodes_dict):
        self_critic_fn = make_self_critic_node(mock_llm)
        result = self_critic_fn({"rewritten_copy": "test", "error": "prior error", "retrieved_nodes": sample_nodes_dict})

        assert result == {}
        mock_llm.with_structured_output.assert_not_called()

    def test_self_critic_returns_clean_on_empty_rewrite(self, mock_llm):
        self_critic_fn = make_self_critic_node(mock_llm)
        result = self_critic_fn({"retrieved_nodes": []})

        assert result["self_critic_is_violation"] is False
        assert result["self_critic_violations"] == []
        mock_llm.with_structured_output.assert_not_called()

    def test_self_critic_on_exception(self, mock_llm, sample_nodes_dict):
        mock_llm.invoke.side_effect = RuntimeError("LLM error")

        self_critic_fn = make_self_critic_node(mock_llm)
        result = self_critic_fn({"rewritten_copy": "test", "retrieved_nodes": sample_nodes_dict})

        assert "error" in result
        assert "자가 검증 실패" in result["error"]

    def test_self_critic_uses_rewritten_copy_not_ad_copy(self, mock_llm, sample_nodes_dict):
        """Self-critic analyzes rewritten_copy, not the original ad_copy."""
        captured_messages = []

        def capture_invoke(messages):
            captured_messages.extend(messages)
            return AnalysisResult(is_violation=False, overall_verdict="pass", violations=[])

        mock_llm.invoke.side_effect = capture_invoke

        self_critic_fn = make_self_critic_node(mock_llm)
        self_critic_fn({
            "ad_copy": "원본 문구",
            "rewritten_copy": "수정된 문구",
            "retrieved_nodes": sample_nodes_dict,
        })

        user_msg = next(m for m in captured_messages if m["role"] == "user")
        assert "수정된 문구" in user_msg["content"]
        assert "원본 문구" not in user_msg["content"]


# ===== TestShouldRewrite =====


class TestShouldRewrite:
    """Tests for initial routing function."""

    def test_should_rewrite_on_violation(self):
        state: AgentState = {"is_violation": True}
        assert should_rewrite(state) == "rewrite"

    def test_should_rewrite_on_clean(self):
        state: AgentState = {"is_violation": False}
        assert should_rewrite(state) == "build_report"

    def test_should_rewrite_on_error(self):
        state: AgentState = {"error": "some error"}
        assert should_rewrite(state) == "build_report"


# ===== TestShouldRetryRewrite =====


class TestShouldRetryRewrite:
    """Tests for self-critic routing function (W6)."""

    def test_should_retry_when_still_violating_under_limit(self):
        state: AgentState = {
            "self_critic_is_violation": True,
            "rewrite_attempts": 1,
        }
        assert should_retry_rewrite(state) == "rewrite"

    def test_should_stop_when_at_max_attempts(self):
        state: AgentState = {
            "self_critic_is_violation": True,
            "rewrite_attempts": _MAX_REWRITES,
        }
        assert should_retry_rewrite(state) == "build_report"

    def test_should_stop_when_over_max_attempts(self):
        state: AgentState = {
            "self_critic_is_violation": True,
            "rewrite_attempts": _MAX_REWRITES + 1,
        }
        assert should_retry_rewrite(state) == "build_report"

    def test_should_stop_when_self_critic_passes(self):
        state: AgentState = {
            "self_critic_is_violation": False,
            "rewrite_attempts": 1,
        }
        assert should_retry_rewrite(state) == "build_report"

    def test_should_stop_on_error(self):
        state: AgentState = {
            "error": "some error",
            "self_critic_is_violation": True,
            "rewrite_attempts": 0,
        }
        assert should_retry_rewrite(state) == "build_report"


# ===== TestBuildReport =====


class TestBuildReport:
    """Tests for report building function."""

    def test_build_report_creates_report(self, sample_violation_finding):
        state: AgentState = {
            "ad_copy": "광고",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "model_used": "test-model",
        }

        result = build_report(state)
        assert "report" in result
        assert result["report"]["copy"] == "광고"

    def test_build_report_verdict_pass(self):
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
        state: AgentState = {
            "ad_copy": "위반",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["overall_verdict"] == "fail"

    def test_build_report_verdict_warn_on_low_severity(self, sample_low_severity_finding):
        state: AgentState = {
            "ad_copy": "경고",
            "product_category": "medical",
            "violations": [sample_low_severity_finding],
            "is_violation": True,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["overall_verdict"] == "warn"

    def test_build_report_includes_rewritten_copy(self, sample_violation_finding):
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

    def test_build_report_includes_rewrite_attempts(self, sample_violation_finding):
        state: AgentState = {
            "ad_copy": "원본",
            "product_category": "medical",
            "violations": [sample_violation_finding],
            "is_violation": True,
            "rewritten_copy": "수정됨",
            "rewrite_attempts": 2,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["rewrite_attempts"] == 2

    def test_build_report_rewrite_attempts_none_when_no_rewrite(self):
        state: AgentState = {
            "ad_copy": "안전",
            "product_category": "medical",
            "violations": [],
            "is_violation": False,
            "model_used": "test",
        }

        result = build_report(state)
        assert result["report"]["rewrite_attempts"] is None


# ===== TestClassifyNode =====


class TestClassifyNode:
    """Tests for category classifier node (W8)."""

    def _classify_response(self, category: str) -> MagicMock:
        resp = MagicMock()
        resp.content = json.dumps({
            "product_category": category,
            "confidence": "high",
            "reasoning": "test",
        })
        return resp

    def test_classify_node_detects_medical(self, mock_llm):
        mock_llm.invoke.return_value = self._classify_response("medical")

        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "라식 수술 전문 병원"})

        assert result["product_category"] == "medical"

    def test_classify_node_detects_cosmetic(self, mock_llm):
        mock_llm.invoke.return_value = self._classify_response("cosmetic")

        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "기능성 화장품 미백 크림"})

        assert result["product_category"] == "cosmetic"

    def test_classify_node_skips_if_category_already_set(self, mock_llm):
        """If product_category is already a known value, skip LLM call."""
        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "test", "product_category": "medical"})

        assert result == {}
        mock_llm.invoke.assert_not_called()

    def test_classify_node_skips_for_all_known_categories(self, mock_llm):
        classify_fn = make_classify_node(mock_llm)
        for category in ("medical", "medical_device", "cosmetic", "health_food"):
            result = classify_fn({"ad_copy": "test", "product_category": category})
            assert result == {}

        mock_llm.invoke.assert_not_called()

    def test_classify_node_runs_when_category_is_unknown(self, mock_llm):
        mock_llm.invoke.return_value = self._classify_response("medical")

        classify_fn = make_classify_node(mock_llm)
        classify_fn({"ad_copy": "test", "product_category": "unknown"})

        mock_llm.invoke.assert_called_once()

    def test_classify_node_runs_when_category_missing(self, mock_llm):
        mock_llm.invoke.return_value = self._classify_response("cosmetic")

        classify_fn = make_classify_node(mock_llm)
        classify_fn({"ad_copy": "test"})

        mock_llm.invoke.assert_called_once()

    def test_classify_node_handles_markdown_fence(self, mock_llm):
        resp = MagicMock()
        resp.content = '```json\n{"product_category": "health_food", "confidence": "medium", "reasoning": "영양제"}\n```'
        mock_llm.invoke.return_value = resp

        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "오메가3 영양제"})

        assert result["product_category"] == "health_food"

    def test_classify_node_falls_back_to_unknown_on_invalid_category(self, mock_llm):
        resp = MagicMock()
        resp.content = json.dumps({"product_category": "invalid_category", "confidence": "low", "reasoning": ""})
        mock_llm.invoke.return_value = resp

        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "test"})

        assert result["product_category"] == "unknown"

    def test_classify_node_handles_empty_ad_copy(self, mock_llm):
        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({})

        assert result["product_category"] == "unknown"
        mock_llm.invoke.assert_not_called()

    def test_classify_node_handles_llm_exception(self, mock_llm):
        mock_llm.invoke.side_effect = RuntimeError("LLM error")

        classify_fn = make_classify_node(mock_llm)
        result = classify_fn({"ad_copy": "test"})

        assert result["product_category"] == "unknown"
        assert "분류 실패" in result.get("error", "")


# ===== TestGraphIntegration =====


class TestGraphIntegration:
    """End-to-end graph integration tests.

    Integration tests always provide product_category to skip the classify node
    LLM call, keeping side_effect lists focused on the detection/rewrite logic.
    TestClassifyNode covers the classify node separately.
    """

    def test_graph_end_to_end_violation_self_critic_passes(
        self, mock_retriever_with_node, mock_llm, sample_violation_finding
    ):
        """Full graph: violation → rewrite → self_critic passes → report."""
        rewrite_response = MagicMock()
        rewrite_response.content = "수정된 문구"

        mock_llm.invoke.side_effect = [
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[sample_violation_finding]),  # analyze
            rewrite_response,  # rewrite
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),  # self_critic passes
        ]

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "100% 완치 보장", "product_category": "medical"})

        assert result["is_violation"] is True
        assert result["rewritten_copy"] == "수정된 문구"
        assert result["rewrite_attempts"] == 1
        assert result["self_critic_is_violation"] is False

    def test_graph_end_to_end_self_critic_retries_then_passes(
        self, mock_retriever_with_node, mock_llm, sample_violation_finding
    ):
        """Full graph: violation → rewrite → self_critic fails → rewrite → self_critic passes."""
        rewrite_v1 = MagicMock()
        rewrite_v1.content = "1차 수정"
        rewrite_v2 = MagicMock()
        rewrite_v2.content = "2차 수정"

        mock_llm.invoke.side_effect = [
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[sample_violation_finding]),  # analyze
            rewrite_v1,  # rewrite (attempt 1)
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[sample_violation_finding]),  # self_critic fails
            rewrite_v2,  # rewrite (attempt 2)
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),  # self_critic passes
        ]

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "100% 완치 보장", "product_category": "medical"})

        assert result["rewritten_copy"] == "2차 수정"
        assert result["rewrite_attempts"] == 2
        assert result["self_critic_is_violation"] is False

    def test_graph_self_critic_stops_at_max_rewrites(
        self, mock_retriever_with_node, mock_llm, sample_violation_finding
    ):
        """Graph stops retrying after _MAX_REWRITES even if self-critic still fails."""
        rewrite_resp = MagicMock()
        rewrite_resp.content = "수정 시도"

        side_effects = [
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[sample_violation_finding]),
        ]
        for _ in range(_MAX_REWRITES):
            side_effects.append(rewrite_resp)
            side_effects.append(AnalysisResult(is_violation=True, overall_verdict="fail", violations=[sample_violation_finding]))

        mock_llm.invoke.side_effect = side_effects

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "100% 완치 보장", "product_category": "medical"})

        assert result["rewrite_attempts"] == _MAX_REWRITES
        assert result["self_critic_is_violation"] is True
        assert "report" in result

    def test_graph_end_to_end_clean(self, mock_retriever_with_node, mock_llm):
        """No violations → skip rewrite → report with pass."""
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "안전한 문구", "product_category": "medical"})

        assert result["is_violation"] is False
        assert result.get("rewritten_copy") is None
        assert result["report"]["overall_verdict"] == "pass"

    def test_graph_with_auto_classify(self, mock_retriever_with_node, mock_llm):
        """When category not provided, classify node runs and sets it."""
        classify_resp = MagicMock()
        classify_resp.content = json.dumps({
            "product_category": "medical",
            "confidence": "high",
            "reasoning": "의료 광고",
        })

        mock_llm.invoke.side_effect = [
            classify_resp,  # classify
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),  # analyze
        ]

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "라식 전문 안과"})

        assert result["product_category"] == "medical"
        assert result["report"]["overall_verdict"] == "pass"

    def test_graph_produces_report(self, mock_retriever_with_node, mock_llm):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        graph = build_graph(retriever=mock_retriever_with_node, llm=mock_llm)
        result = graph.invoke({"ad_copy": "test", "product_category": "medical"})

        assert "report" in result
        assert "copy" in result["report"]
        assert "overall_verdict" in result["report"]

    def test_graph_handles_retriever_error(self, mock_retriever, mock_llm):
        mock_retriever.retrieve.side_effect = RuntimeError("Retriever error")

        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        result = graph.invoke({"ad_copy": "test", "product_category": "medical"})

        assert "report" in result or "error" in result

    def test_graph_compiles(self, mock_retriever, mock_llm):
        graph = build_graph(retriever=mock_retriever, llm=mock_llm)
        assert graph is not None
        assert hasattr(graph, "invoke")
