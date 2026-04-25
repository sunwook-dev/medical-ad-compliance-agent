from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ProductCategory = Literal["medical", "medical_device", "cosmetic", "health_food", "unknown"]
Severity = Literal["high", "medium", "low"]


Granularity = Literal["article", "paragraph", "item"]


class LawArticle(BaseModel):
    """A single node in a Korean statute hierarchy.

    Granularity levels:
      - article   → a whole 조 (article) including all its 항/호
      - paragraph → a single 항
      - item      → a single 호
    """

    law_name: str = Field(..., description="e.g. 의료법")
    law_id: str | None = Field(default=None, description="MST/법령 ID from law.go.kr")
    article_no: str = Field(..., description="e.g. 제56조 or 제56조의2")
    clause_no: str | None = Field(default=None, description="e.g. 제2항 or 제2항 제1호")
    title: str | None = Field(default=None, description="조문 제목, e.g. 의료광고의 금지 등")
    text: str
    granularity: Granularity = "article"

    part: str | None = Field(default=None, description="편")
    chapter: str | None = Field(default=None, description="장")
    section: str | None = Field(default=None, description="절")
    sub_section: str | None = Field(default=None, description="관")

    effective_date: date | None = None
    proclamation_date: date | None = None
    source_url: str | None = None

    @property
    def citation(self) -> str:
        parts = [self.law_name, self.article_no]
        if self.clause_no:
            parts.append(self.clause_no)
        return " ".join(parts)

    @property
    def hierarchy_path(self) -> str:
        """Human-readable breadcrumb, e.g. '제3편 > 제2장 > 의료광고'."""
        segs = [s for s in (self.part, self.chapter, self.section, self.sub_section) if s]
        return " > ".join(segs)


class RegulationCase(BaseModel):
    """A past violation case (administrative ruling or pre-screening rejection)."""

    case_id: str
    source: Literal["식약처", "의사협회심의", "소비자원", "기타"]
    advertiser: str | None = None
    violation_text: str
    violated_articles: list[str] = Field(default_factory=list)
    penalty: str | None = None
    reasoning: str | None = None
    ruled_at: date | None = None
    source_url: str | None = None


class ViolationFinding(BaseModel):
    """One violation detected in a candidate copy."""

    span: str = Field(..., description="verbatim excerpt that triggers the finding")
    article_citation: str
    severity: Severity
    rationale: str
    suggested_fix: str | None = None


class ViolationReport(BaseModel):
    """Output of the compliance agent."""

    copy: str
    product_category: ProductCategory
    findings: list[ViolationFinding] = Field(default_factory=list)
    overall_verdict: Literal["pass", "warn", "fail"]
    rewritten_copy: str | None = None
    evaluated_with: str = Field(..., description="model/agent identifier")
    rewrite_attempts: int | None = None
    latency_ms: int | None = None
    token_usage: dict[str, int] | None = None
