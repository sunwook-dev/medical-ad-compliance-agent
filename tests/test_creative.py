"""Unit and integration tests for the ad copy generation agent (W7)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from medmkt.agents.creative_graph import build_creative_graph
from medmkt.agents.creative_nodes import (
    CreativeState,
    build_creative_report,
    make_compliance_filter_node,
    make_generate_node,
)
from medmkt.agents.nodes import AnalysisResult, LLMClient, RetrieverProtocol
from medmkt.schemas.creative import CopyRequest, CopyVariant, Persona


# ===== Fixtures =====


@pytest.fixture
def sample_persona() -> Persona:
    return Persona(
        name="30대 직장인 라식 희망자",
        age_range="30-39",
        gender="무관",
        concerns=["빠른 회복", "통증 없는 수술", "안전성"],
        tone="전문적인",
    )


@pytest.fixture
def sample_request(sample_persona) -> CopyRequest:
    return CopyRequest(
        product_name="스마일라식",
        product_category="medical",
        key_benefits=["무통증 수술", "당일 회복", "10년 보증"],
        restrictions=["100% 완치", "최고"],
        persona=sample_persona,
        num_variants=2,
    )


@pytest.fixture
def sample_variant() -> CopyVariant:
    return CopyVariant(
        headline="일상으로 빠르게",
        body="스마일라식으로 당일 수술 후 다음 날부터 업무 복귀가 가능합니다.",
        cta="무료 상담 예약하기",
        full_text="일상으로 빠르게\n\n스마일라식으로 당일 수술 후 다음 날부터 업무 복귀가 가능합니다.\n\n무료 상담 예약하기",
    )


@pytest.fixture
def mock_llm() -> MagicMock:
    mock = MagicMock(spec=LLMClient)
    mock.with_structured_output.return_value = mock
    return mock


@pytest.fixture
def mock_retriever() -> MagicMock:
    return MagicMock(spec=RetrieverProtocol)


@pytest.fixture
def mock_retriever_empty(mock_retriever) -> MagicMock:
    mock_retriever.retrieve.return_value = []
    return mock_retriever


# ===== TestCreativeState =====


class TestCreativeState:
    def test_state_accepts_request(self, sample_request):
        state: CreativeState = {"request": sample_request.model_dump()}
        assert state["request"]["product_name"] == "스마일라식"

    def test_state_allows_partial(self):
        state: CreativeState = {"error": "test error"}
        assert "raw_variants" not in state


# ===== TestGenerateNode =====


class TestGenerateNode:
    def _llm_response(self, variants: list[dict]) -> MagicMock:
        resp = MagicMock()
        resp.content = json.dumps(variants)
        return resp

    def test_generate_node_calls_llm(self, mock_llm, sample_request):
        mock_llm.invoke.return_value = self._llm_response([
            {"headline": "H1", "body": "B1", "cta": "C1"},
            {"headline": "H2", "body": "B2", "cta": "C2"},
        ])

        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        mock_llm.invoke.assert_called_once()
        assert "raw_variants" in result

    def test_generate_node_returns_correct_count(self, mock_llm, sample_request):
        mock_llm.invoke.return_value = self._llm_response([
            {"headline": "H1", "body": "B1", "cta": "C1"},
            {"headline": "H2", "body": "B2", "cta": "C2"},
        ])

        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        assert len(result["raw_variants"]) == 2

    def test_generate_node_variant_has_full_text(self, mock_llm, sample_request):
        mock_llm.invoke.return_value = self._llm_response([
            {"headline": "HEADLINE", "body": "BODY", "cta": "CTA"},
        ])

        sample_request.num_variants = 1
        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        variant = result["raw_variants"][0]
        assert "HEADLINE" in variant["full_text"]
        assert "BODY" in variant["full_text"]
        assert "CTA" in variant["full_text"]

    def test_generate_node_handles_json_with_variants_key(self, mock_llm, sample_request):
        resp = MagicMock()
        resp.content = json.dumps({"variants": [{"headline": "H", "body": "B", "cta": "C"}]})
        mock_llm.invoke.return_value = resp

        sample_request.num_variants = 1
        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        assert len(result["raw_variants"]) == 1

    def test_generate_node_handles_markdown_code_fence(self, mock_llm, sample_request):
        resp = MagicMock()
        resp.content = '```json\n[{"headline": "H", "body": "B", "cta": "C"}]\n```'
        mock_llm.invoke.return_value = resp

        sample_request.num_variants = 1
        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        assert len(result["raw_variants"]) == 1

    def test_generate_node_returns_error_on_empty_request(self, mock_llm):
        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({})

        assert "error" in result
        mock_llm.invoke.assert_not_called()

    def test_generate_node_returns_error_on_llm_failure(self, mock_llm, sample_request):
        mock_llm.invoke.side_effect = RuntimeError("LLM timeout")

        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        assert "error" in result
        assert "카피 생성 실패" in result["error"]

    def test_generate_node_caps_variants_at_num_variants(self, mock_llm, sample_request):
        """LLM returning more variants than requested should be capped."""
        mock_llm.invoke.return_value = self._llm_response([
            {"headline": f"H{i}", "body": f"B{i}", "cta": f"C{i}"}
            for i in range(5)  # 5 items, but num_variants=2
        ])

        generate_fn = make_generate_node(mock_llm)
        result = generate_fn({"request": sample_request.model_dump()})

        assert len(result["raw_variants"]) == sample_request.num_variants


# ===== TestComplianceFilterNode =====


class TestComplianceFilterNode:
    def test_filter_passes_compliant_variant(
        self, mock_retriever_empty, mock_llm, sample_request, sample_variant
    ):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        filter_fn = make_compliance_filter_node(mock_retriever_empty, mock_llm)
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
        }
        result = filter_fn(state)

        assert len(result["compliant_variants"]) == 1
        assert len(result["violating_variants"]) == 0

    def test_filter_blocks_violating_variant(
        self, mock_retriever_empty, mock_llm, sample_request, sample_variant
    ):
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=True, overall_verdict="fail", violations=[]
        )

        filter_fn = make_compliance_filter_node(mock_retriever_empty, mock_llm)
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
        }
        result = filter_fn(state)

        assert len(result["compliant_variants"]) == 0
        assert len(result["violating_variants"]) == 1

    def test_filter_handles_mixed_variants(
        self, mock_retriever_empty, mock_llm, sample_request, sample_variant
    ):
        mock_llm.invoke.side_effect = [
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[]),
        ]

        filter_fn = make_compliance_filter_node(mock_retriever_empty, mock_llm)
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump(), sample_variant.model_dump()],
        }
        result = filter_fn(state)

        assert len(result["compliant_variants"]) == 1
        assert len(result["violating_variants"]) == 1

    def test_filter_skips_on_error_state(self, mock_retriever_empty, mock_llm, sample_request):
        filter_fn = make_compliance_filter_node(mock_retriever_empty, mock_llm)
        result = filter_fn({"request": sample_request.model_dump(), "error": "prior error"})

        assert result == {}
        mock_llm.with_structured_output.assert_not_called()

    def test_filter_treats_failed_check_as_compliant(
        self, mock_retriever_empty, mock_llm, sample_request, sample_variant
    ):
        """If compliance check fails (LLM error), variant is kept as compliant."""
        mock_llm.invoke.side_effect = RuntimeError("LLM error")

        filter_fn = make_compliance_filter_node(mock_retriever_empty, mock_llm)
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
        }
        result = filter_fn(state)

        assert len(result["compliant_variants"]) == 1

    def test_filter_retrieves_using_product_info(
        self, mock_retriever, mock_llm, sample_request, sample_variant
    ):
        """Retriever is called with product name as query."""
        mock_retriever.retrieve.return_value = []
        mock_llm.invoke.return_value = AnalysisResult(
            is_violation=False, overall_verdict="pass", violations=[]
        )

        filter_fn = make_compliance_filter_node(mock_retriever, mock_llm)
        filter_fn({
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
        })

        mock_retriever.retrieve.assert_called_once()
        call_kwargs = mock_retriever.retrieve.call_args
        assert "스마일라식" in call_kwargs[1]["query"]


# ===== TestBuildCreativeReport =====


class TestBuildCreativeReport:
    def test_report_contains_product_info(self, sample_request, sample_variant):
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
            "compliant_variants": [sample_variant.model_dump()],
            "violating_variants": [],
            "model_used": "test-model",
        }

        result = build_creative_report(state)
        assert result["report"]["product_name"] == "스마일라식"

    def test_report_contains_persona_name(self, sample_request, sample_variant):
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump()],
            "compliant_variants": [sample_variant.model_dump()],
            "violating_variants": [],
            "model_used": "test",
        }

        result = build_creative_report(state)
        assert result["report"]["persona_name"] == "30대 직장인 라식 희망자"

    def test_report_total_generated_count(self, sample_request, sample_variant):
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump(), sample_variant.model_dump()],
            "compliant_variants": [sample_variant.model_dump()],
            "violating_variants": [sample_variant.model_dump()],
            "model_used": "test",
        }

        result = build_creative_report(state)
        assert result["report"]["total_generated"] == 2

    def test_report_compliant_and_violating_split(self, sample_request, sample_variant):
        state: CreativeState = {
            "request": sample_request.model_dump(),
            "raw_variants": [sample_variant.model_dump(), sample_variant.model_dump()],
            "compliant_variants": [sample_variant.model_dump()],
            "violating_variants": [sample_variant.model_dump()],
            "model_used": "test",
        }

        result = build_creative_report(state)
        assert len(result["report"]["compliant_variants"]) == 1
        assert len(result["report"]["violating_variants"]) == 1


# ===== TestCreativeGraphIntegration =====


class TestCreativeGraphIntegration:
    def _make_variant_response(self, n: int) -> MagicMock:
        resp = MagicMock()
        resp.content = json.dumps([
            {"headline": f"H{i}", "body": f"B{i}", "cta": f"C{i}"}
            for i in range(n)
        ])
        return resp

    def test_graph_compiles(self, mock_retriever_empty, mock_llm):
        graph = build_creative_graph(retriever=mock_retriever_empty, llm=mock_llm)
        assert graph is not None
        assert hasattr(graph, "invoke")

    def test_graph_end_to_end_all_compliant(
        self, mock_retriever_empty, mock_llm, sample_request
    ):
        """Full pipeline: generate 2 variants, both pass compliance."""
        mock_llm.invoke.side_effect = [
            self._make_variant_response(2),  # generate
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),  # filter v1
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),  # filter v2
        ]

        graph = build_creative_graph(retriever=mock_retriever_empty, llm=mock_llm)
        result = graph.invoke({"request": sample_request.model_dump()})

        assert "report" in result
        assert result["report"]["total_generated"] == 2
        assert len(result["report"]["compliant_variants"]) == 2
        assert len(result["report"]["violating_variants"]) == 0

    def test_graph_end_to_end_mixed_compliance(
        self, mock_retriever_empty, mock_llm, sample_request
    ):
        """Full pipeline: 1 compliant, 1 violating."""
        mock_llm.invoke.side_effect = [
            self._make_variant_response(2),
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),
            AnalysisResult(is_violation=True, overall_verdict="fail", violations=[]),
        ]

        graph = build_creative_graph(retriever=mock_retriever_empty, llm=mock_llm)
        result = graph.invoke({"request": sample_request.model_dump()})

        assert len(result["report"]["compliant_variants"]) == 1
        assert len(result["report"]["violating_variants"]) == 1

    def test_graph_produces_generative_report_schema(
        self, mock_retriever_empty, mock_llm, sample_request
    ):
        """Report output matches GenerativeReport schema fields."""
        mock_llm.invoke.side_effect = [
            self._make_variant_response(1),
            AnalysisResult(is_violation=False, overall_verdict="pass", violations=[]),
        ]

        sample_request.num_variants = 1
        graph = build_creative_graph(retriever=mock_retriever_empty, llm=mock_llm)
        result = graph.invoke({"request": sample_request.model_dump()})

        report = result["report"]
        for field in ("product_name", "product_category", "persona_name",
                      "total_generated", "compliant_variants", "violating_variants",
                      "generated_with"):
            assert field in report, f"Missing field: {field}"
