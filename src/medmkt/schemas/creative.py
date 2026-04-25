"""Schemas for ad copy generation (W7)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from medmkt.schemas.regulation import ProductCategory

AdTone = Literal["친근한", "전문적인", "감성적인", "신뢰감있는"]


class Persona(BaseModel):
    """Target audience persona for ad copy generation."""

    name: str = Field(..., description="e.g. '30대 직장인 라식 희망자'")
    age_range: str = Field(..., description="e.g. '30-39'")
    gender: str | None = None
    concerns: list[str] = Field(
        ..., description="주요 관심사 e.g. ['빠른 회복', '통증 없는 수술']"
    )
    tone: AdTone = "친근한"


class CopyRequest(BaseModel):
    """Request to generate ad copy variants."""

    product_name: str
    product_category: ProductCategory
    key_benefits: list[str] = Field(..., description="강조할 핵심 혜택")
    restrictions: list[str] = Field(
        default_factory=list, description="절대 언급하지 말아야 할 표현"
    )
    persona: Persona
    num_variants: int = Field(default=3, ge=1, le=5)


class CopyVariant(BaseModel):
    """One generated ad copy variant."""

    headline: str = Field(..., description="광고 헤드라인 (15자 이내)")
    body: str = Field(..., description="본문 카피 (50-100자)")
    cta: str = Field(..., description="행동 유도 문구 (Call-to-Action)")
    full_text: str = Field(..., description="headline + body + cta 합산 전문")


class GenerativeReport(BaseModel):
    """Output of the creative generation agent."""

    product_name: str
    product_category: ProductCategory
    persona_name: str
    total_generated: int
    compliant_variants: list[CopyVariant]
    violating_variants: list[CopyVariant]
    generated_with: str
    latency_ms: int | None = None
