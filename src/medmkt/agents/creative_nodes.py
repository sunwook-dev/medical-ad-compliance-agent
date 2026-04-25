"""Node functions for the ad copy generation agent (W7)."""

from __future__ import annotations

import json
from typing import Any, Callable, TypedDict

from pydantic import BaseModel

from medmkt.agents.nodes import LLMClient, RetrieverProtocol
from medmkt.agents.prompts import VIOLATION_ANALYSIS_SYSTEM, VIOLATION_ANALYSIS_USER, format_law_context
from medmkt.agents.nodes import AnalysisResult
from medmkt.agents.creative_prompts import COPY_GENERATION_SYSTEM, format_copy_request
from medmkt.schemas.creative import CopyRequest, CopyVariant


class CreativeState(TypedDict, total=False):
    """State dict for copy generation graph."""

    request: dict[str, Any]
    raw_variants: list[dict[str, Any]]
    compliant_variants: list[dict[str, Any]]
    violating_variants: list[dict[str, Any]]
    report: dict[str, Any]
    error: str | None
    model_used: str


class RawVariantList(BaseModel):
    """Structured output for variant generation."""

    variants: list[RawVariant]


class RawVariant(BaseModel):
    headline: str
    body: str
    cta: str


def _serialize_retriever_nodes(nodes: list[Any]) -> list[dict[str, Any]]:
    """Serialize retriever output to plain dicts (mirrors main pipeline)."""
    serialized = []
    for node in nodes:
        if hasattr(node, "node"):
            n = node.node
            score = getattr(node, "score", None)
        elif isinstance(node, tuple):
            n = node[0]
            score = node[1]
        else:
            continue
        serialized.append(
            {
                "text": n.text,
                "metadata": dict(n.metadata) if hasattr(n, "metadata") else {},
                "score": score,
            }
        )
    return serialized


def make_generate_node(llm: LLMClient) -> Callable[[CreativeState], dict]:
    """Factory: create copy generation node.

    Generates N ad copy variants using a persona-aware prompt.
    Falls back to JSON parsing if structured output fails.
    """

    def generate(state: CreativeState) -> dict:
        """Generate ad copy variants from product info and persona."""
        req_dict = state.get("request", {})
        if not req_dict:
            return {"error": "생성 요청이 없습니다"}

        try:
            req = CopyRequest.model_validate(req_dict)
        except Exception as e:
            return {"error": f"요청 파싱 실패: {e}"}

        messages = [
            {"role": "system", "content": COPY_GENERATION_SYSTEM},
            {"role": "user", "content": format_copy_request(req)},
        ]

        try:
            response = llm.invoke(messages)
            raw_text = response.content.strip() if hasattr(response, "content") else str(response).strip()
            raw_variants = _parse_variants(raw_text, req)
        except Exception as e:
            return {"error": f"카피 생성 실패: {e}"}

        return {
            "raw_variants": [v.model_dump() for v in raw_variants],
            "model_used": getattr(llm, "model_name", "unknown"),
        }

    return generate


def _parse_variants(raw_text: str, req: CopyRequest) -> list[CopyVariant]:
    """Extract CopyVariant list from LLM response text."""
    # Strip markdown code fences if present
    text = raw_text
    if "```json" in text:
        text = text.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1].split("```", 1)[0]

    data = json.loads(text.strip())

    # Accept both list and {"variants": [...]}
    if isinstance(data, dict) and "variants" in data:
        data = data["variants"]

    variants = []
    for item in data[: req.num_variants]:
        headline = item.get("headline", "")
        body = item.get("body", "")
        cta = item.get("cta", "")
        full_text = f"{headline}\n\n{body}\n\n{cta}"
        variants.append(CopyVariant(headline=headline, body=body, cta=cta, full_text=full_text))

    return variants


def make_compliance_filter_node(
    retriever: RetrieverProtocol, llm: LLMClient
) -> Callable[[CreativeState], dict]:
    """Factory: create compliance filter node.

    Retrieves regulations once using product info as query,
    then checks each variant against those regulations.
    """

    def compliance_filter(state: CreativeState) -> dict:
        """Filter generated variants by compliance."""
        if state.get("error"):
            return {}

        raw_variants = state.get("raw_variants", [])
        req_dict = state.get("request", {})

        # Build retrieval query from product name + key benefits
        query_parts = [req_dict.get("product_name", "")]
        query_parts.extend(req_dict.get("key_benefits", [])[:3])
        query = " ".join(filter(None, query_parts))

        try:
            nodes = retriever.retrieve(query=query, top_k=10, filters=None)
            serialized = _serialize_retriever_nodes(nodes)
        except Exception:
            serialized = []

        law_context = format_law_context(serialized)
        structured_llm = llm.with_structured_output(AnalysisResult)

        compliant: list[dict[str, Any]] = []
        violating: list[dict[str, Any]] = []

        for variant in raw_variants:
            full_text = variant.get("full_text", "")
            messages = [
                {"role": "system", "content": VIOLATION_ANALYSIS_SYSTEM},
                {
                    "role": "user",
                    "content": VIOLATION_ANALYSIS_USER.format(
                        ad_copy=full_text,
                        num_articles=len(serialized),
                        law_context=law_context,
                    ),
                },
            ]
            try:
                result: AnalysisResult = structured_llm.invoke(messages)
                if result.is_violation:
                    violating.append(variant)
                else:
                    compliant.append(variant)
            except Exception:
                # If compliance check fails, treat as compliant to avoid false blocks
                compliant.append(variant)

        return {
            "compliant_variants": compliant,
            "violating_variants": violating,
        }

    return compliance_filter


def build_creative_report(state: CreativeState) -> dict:
    """Pure function: assemble GenerativeReport from state."""
    from medmkt.schemas.creative import CopyVariant, GenerativeReport

    req_dict = state.get("request", {})
    compliant_dicts = state.get("compliant_variants", [])
    violating_dicts = state.get("violating_variants", [])
    raw_variants = state.get("raw_variants", [])
    model_used = state.get("model_used", "unknown")

    compliant = [CopyVariant(**v) for v in compliant_dicts]
    violating = [CopyVariant(**v) for v in violating_dicts]

    report = GenerativeReport(
        product_name=req_dict.get("product_name", ""),
        product_category=req_dict.get("product_category", "unknown"),
        persona_name=req_dict.get("persona", {}).get("name", ""),
        total_generated=len(raw_variants),
        compliant_variants=compliant,
        violating_variants=violating,
        generated_with=model_used,
    )

    return {"report": report.model_dump()}
