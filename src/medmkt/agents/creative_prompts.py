"""Prompt templates for ad copy generation agent (W7)."""

from __future__ import annotations

from medmkt.schemas.creative import CopyRequest

COPY_GENERATION_SYSTEM = """\
당신은 한국 의료/미용 광고 전문 카피라이터입니다.
주어진 제품 정보와 타겟 페르소나를 분석하여 매력적이고 효과적인 광고 문구를 생성합니다.

## 카피 작성 원칙

1. 페르소나의 핵심 관심사를 직접 공략하는 헤드라인
2. 감정적 공감 + 구체적 혜택으로 구성된 본문
3. 명확하고 행동을 유도하는 CTA
4. 의료광고 규제상 과장 표현(100% 완치, 최고, 1위 등) 회피
5. 지정된 어조(톤)에 맞는 언어 선택

## 출력 형식

반드시 다음 JSON 배열로만 응답하세요:
```json
[
  {
    "headline": "헤드라인 (15자 이내)",
    "body": "본문 카피 (50-100자)",
    "cta": "행동 유도 문구"
  }
]
```
"""

COPY_GENERATION_USER = """\
## 제품 정보

- 제품명: {product_name}
- 카테고리: {product_category}
- 핵심 혜택: {key_benefits}
- 금지 표현: {restrictions}

## 타겟 페르소나

- 이름: {persona_name}
- 연령대: {age_range}
- 성별: {gender}
- 주요 관심사: {concerns}
- 원하는 광고 톤: {tone}

위 정보를 바탕으로 {num_variants}개의 광고 카피 변형을 생성하세요.
각 변형은 서로 다른 접근 방식을 취해야 합니다.
"""


def format_copy_request(req: CopyRequest) -> str:
    """Format CopyRequest into user prompt content."""
    return COPY_GENERATION_USER.format(
        product_name=req.product_name,
        product_category=req.product_category,
        key_benefits=", ".join(req.key_benefits),
        restrictions=", ".join(req.restrictions) if req.restrictions else "없음",
        persona_name=req.persona.name,
        age_range=req.persona.age_range,
        gender=req.persona.gender or "무관",
        concerns=", ".join(req.persona.concerns),
        tone=req.persona.tone,
        num_variants=req.num_variants,
    )
