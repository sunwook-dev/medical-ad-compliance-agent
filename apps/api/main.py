"""FastAPI entry point for the medical advertising compliance agent."""

from __future__ import annotations

import asyncio
import time

from fastapi import FastAPI, HTTPException

from medmkt import __version__
from medmkt.config import get_settings
from medmkt.schemas import ViolationReport
from medmkt.schemas.creative import CopyRequest, GenerativeReport
from medmkt.utils import get_logger, setup_logging

settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)

app = FastAPI(
    title="Medical Marketing AI Assistant",
    version=__version__,
    description="Compliance checker + ad creative generator for healthcare/beauty marketing.",
)


from pydantic import BaseModel


class InspectRequest(BaseModel):
    copy: str
    product_category: str | None = None


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "env": settings.app_env}


@app.post("/inspect", response_model=ViolationReport)
async def inspect(req: InspectRequest) -> ViolationReport:
    """Run the compliance agent on the given ad copy.

    Executes the full LangGraph pipeline:
      retrieve → analyze → (rewrite → self_critic)* → build_report
    """
    from medmkt.agents.graph import get_compiled_graph

    logger.info("inspect_request", copy_len=len(req.copy), category=req.product_category)

    graph = get_compiled_graph()
    start = time.monotonic()

    try:
        result = await asyncio.to_thread(
            graph.invoke,
            {
                "ad_copy": req.copy,
                "product_category": req.product_category or "unknown",
            },
        )
    except Exception as e:
        logger.error("inspect_failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {e}")

    latency_ms = int((time.monotonic() - start) * 1000)

    report_data = result.get("report")
    if report_data is None:
        raise HTTPException(status_code=500, detail="Agent produced no report")

    report_data["latency_ms"] = latency_ms
    logger.info(
        "inspect_complete",
        verdict=report_data.get("overall_verdict"),
        rewrite_attempts=report_data.get("rewrite_attempts"),
        latency_ms=latency_ms,
    )

    return ViolationReport(**report_data)


@app.post("/generate", response_model=GenerativeReport)
async def generate(req: CopyRequest) -> GenerativeReport:
    """Generate persona-targeted ad copy variants and filter by compliance.

    Executes the creative generation pipeline:
      generate_variants → compliance_filter → build_creative_report
    """
    from medmkt.agents.creative_graph import get_compiled_creative_graph

    logger.info(
        "generate_request",
        product=req.product_name,
        category=req.product_category,
        persona=req.persona.name,
        num_variants=req.num_variants,
    )

    graph = get_compiled_creative_graph()
    start = time.monotonic()

    try:
        result = await asyncio.to_thread(
            graph.invoke,
            {"request": req.model_dump()},
        )
    except Exception as e:
        logger.error("generate_failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Creative agent execution failed: {e}")

    latency_ms = int((time.monotonic() - start) * 1000)

    report_data = result.get("report")
    if report_data is None:
        raise HTTPException(status_code=500, detail="Creative agent produced no report")

    report_data["latency_ms"] = latency_ms
    logger.info(
        "generate_complete",
        compliant=len(report_data.get("compliant_variants", [])),
        violating=len(report_data.get("violating_variants", [])),
        latency_ms=latency_ms,
    )

    return GenerativeReport(**report_data)
