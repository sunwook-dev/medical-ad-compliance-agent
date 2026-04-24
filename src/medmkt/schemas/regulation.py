from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ProductCategory = Literal["medical", "medical_device", "cosmetic", "health_food", "unknown"]
Severity = Literal["high", "medium", "low"]


class LawArticle(BaseModel):
    """A single article/clause inside a Korean statute."""

    law_name: str = Field(..., description="e.g. 의료법")
    law_id: str | None = Field(default=None, description="MST/법령 ID from law.go.kr")
    article_no: str = Field(..., description="e.g. 제56조")
    clause_no: str | None = Field(default=None, description="e.g. 제2항 제1호")
    title: str | None = None
    text: str
    effective_date: date | None = None
    source_url: str | None = None

    @property
    def citation(self) -> str:
        parts = [self.law_name, self.article_no]
        if self.clause_no:
            parts.append(self.clause_no)
        return " ".join(parts)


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
    latency_ms: int | None = None
    token_usage: dict[str, int] | None = None
