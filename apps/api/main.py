"""FastAPI entry point.

W1 serves only health + echo; real endpoints land in W5+ once the detector agent exists.
"""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from medmkt import __version__
from medmkt.config import get_settings
from medmkt.schemas import ViolationReport
from medmkt.utils import get_logger, setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)

app = FastAPI(
    title="Medical Marketing AI Assistant",
    version=__version__,
    description="Compliance checker + ad creative generator for healthcare/beauty marketing.",
)


class InspectRequest(BaseModel):
    copy: str
    product_category: str | None = None


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "env": settings.app_env}


@app.post("/inspect", response_model=ViolationReport)
async def inspect(req: InspectRequest) -> ViolationReport:
    """Placeholder stub. Real implementation lands in W5 (detector agent)."""
    logger.info("inspect_stub", copy_len=len(req.copy))
    return ViolationReport(
        copy=req.copy,
        product_category=req.product_category or "unknown",  # type: ignore[arg-type]
        findings=[],
        overall_verdict="pass",
        rewritten_copy=None,
        evaluated_with="stub-v0",
    )
