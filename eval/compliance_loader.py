"""Loader for W9 compliance benchmark dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from medmkt.schemas.regulation import ProductCategory, Severity

Difficulty = Literal["clear_violation", "clean", "grey_area", "edge_case"]


class GroundTruth(BaseModel):
    """Ground-truth annotation for one benchmark item."""

    is_violation: bool
    violated_articles: list[str] = Field(
        default_factory=list,
        description="Expected article citations e.g. ['의료법 제56조 제2항 제1호']",
    )
    severity: Severity | None = None


class ComplianceItem(BaseModel):
    """One benchmark item for the compliance evaluation."""

    id: str
    ad_copy: str
    product_category: ProductCategory
    difficulty: Difficulty
    ground_truth: GroundTruth
    notes: str | None = None


class ComplianceBenchmark(BaseModel):
    """Container for the full benchmark dataset."""

    version: str
    description: str
    items: list[ComplianceItem]

    @property
    def violations(self) -> list[ComplianceItem]:
        return [i for i in self.items if i.ground_truth.is_violation]

    @property
    def clean(self) -> list[ComplianceItem]:
        return [i for i in self.items if not i.ground_truth.is_violation]

    def by_difficulty(self, difficulty: Difficulty) -> list[ComplianceItem]:
        return [i for i in self.items if i.difficulty == difficulty]


def load_compliance_dataset(path: str | Path) -> ComplianceBenchmark:
    """Load and validate a compliance benchmark JSON file.

    Args:
        path: Path to the JSON benchmark file.

    Returns:
        Validated ComplianceBenchmark.

    Raises:
        FileNotFoundError: If path does not exist.
        ValueError: If JSON structure is invalid.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Benchmark not found: {path}")

    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    return ComplianceBenchmark.model_validate(data)
