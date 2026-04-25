"""Prompt templates and formatters for agent nodes."""

from __future__ import annotations

from medmkt.schemas.regulation import ViolationFinding

# ──────────────────────────────────────────────────────────────────────────────
# Category Classifier prompts
# ──────────────────────────────────────────────────────────────────────────────

CLASSIFICATION_SYSTEM = """\
당신은 한국 의료/미용 광고 규제 전문가입니다.
주어진 광고 문구가 어느 제품·서비스 카테고리에 속하는지 분류합니다.

## 카테고리 정의

- medical: 의료기관·의사·수술·치료·진료·처방 관련 (라식, 성형, 한방 포함)
- medical_device: 의료기기·체외진단기기·보조기구 관련
- cosmetic: 화장품·기능성화장품·뷰티 제품 관련
- health_food: 건강기능식품·영양제·건강보조식품 관련
- unknown: 위 카테고리에 해당하지 않거나 판단 불가

## 출력 형식

반드시 JSON으로만 응답하세요:
```json
{"product_category": "medical", "confidence": "high", "reasoning": "분류 근거"}
```
confidence: "high" | "medium" | "low"
"""

CLASSIFICATION_USER = """\
다음 광고 문구의 제품 카테고리를 분류하세요:

{ad_copy}
"""

VIOLATION_ANALYSIS_SYSTEM = """\
당신은 한국 의료광고 법령 전문가입니다.
주어진 광고 문구와 관련 법령 조항을 검토하여 위반 여부를 판단합니다.

## 판단 기준

- 의료법 제56조: 의료광고 금지 사항 (신의료기술, 치료경험담, 거짓 내용, 타 의료기관 비교)
- 의료기기법: 허가받지 않은 효능·효과 표방 금지
- 화장품법: 의약품으로 오인할 수 있는 표현 금지

## 출력 형식

반드시 JSON으로만 응답하세요. 다른 텍스트 없이 다음 형식:
```json
{
  "is_violation": true/false,
  "overall_verdict": "pass" | "warn" | "fail",
  "violations": [
    {
      "span": "위반되는 원문 구절 그대로",
      "article_citation": "의료법 제56조 제2항 제1호",
      "severity": "high" | "medium" | "low",
      "rationale": "위반 이유 설명",
      "suggested_fix": "수정 제안 (선택)"
    }
  ]
}
```
"""

VIOLATION_ANALYSIS_USER = """\
## 검토 대상 광고 문구

{ad_copy}

## 관련 법령 조항 ({num_articles}개)

{law_context}

위 광고 문구가 관련 법령을 위반하는지 분석하세요.
"""

REVISION_SYSTEM = """\
당신은 한국 의료광고 법령 준수 전문가입니다.
위반 사항이 있는 광고 문구를 법령에 맞게 수정합니다.

## 수정 원칙

1. 원문의 의도와 마케팅 효과를 최대한 보존
2. 위반 표현만 제거하거나 완화 — 문장 전체를 바꾸지 않음
3. "도움이 될 수 있습니다", "개인차가 있습니다" 등 면책 표현 활용
4. 수정 후에도 광고로서 가치가 있어야 함
"""

REVISION_USER = """\
## 원본 광고 문구

{ad_copy}

## 위반 항목

{violations_summary}

위 위반 사항을 수정한 광고 문구를 작성하세요.
수정된 문구만 출력하고, 설명은 포함하지 마세요.
"""


def format_law_context(nodes: list[dict]) -> str:
    """Format retrieved nodes into law context for LLM.

    Args:
        nodes: List of retrieved node dicts with text, metadata, score.

    Returns:
        Formatted law context string.
    """
    if not nodes:
        return "(법령 조항 없음)"

    lines = []
    for i, node in enumerate(nodes, 1):
        citation = node.get("metadata", {}).get("citation", "?")
        text = node.get("text", "")[:200]
        score = node.get("score", 0)
        lines.append(f"[{i}] {citation} (점수: {score:.3f})\n{text}…")

    return "\n\n".join(lines)


def format_violations_summary(violations: list[ViolationFinding]) -> str:
    """Format violations into summary for revision prompt.

    Args:
        violations: List of ViolationFinding.

    Returns:
        Summary string for prompt.
    """
    if not violations:
        return "(위반 항목 없음)"

    lines = []
    for i, v in enumerate(violations, 1):
        lines.append(
            f"[{i}] {v.article_citation}\n"
            f"  구절: {v.span!r}\n"
            f"  심각도: {v.severity.upper()}\n"
            f"  이유: {v.rationale}"
        )

    return "\n".join(lines)
