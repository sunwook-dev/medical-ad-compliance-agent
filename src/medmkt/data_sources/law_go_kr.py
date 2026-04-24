"""Thin client for the Korean national law OpenAPI (law.go.kr DRF).

Docs: https://open.law.go.kr/LSO/openApi/guideList.do

Register with an email → the id portion (before @) becomes the `OC` query param.
All endpoints are GET with no auth header; throttle is generous for dev use.

Scope here is intentionally narrow: pull full text of a specific law by name,
plus list-search. Parsing into LawArticle objects happens in the ingestion step.
"""

from __future__ import annotations

from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from medmkt.config import get_settings
from medmkt.utils import get_logger

logger = get_logger(__name__)


class LawGoKrClient:
    """Minimal async client covering the two endpoints we need for W1."""

    def __init__(
        self,
        oc: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self.oc = oc or settings.law_api_oc
        self.base_url = base_url or settings.law_api_base
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self._owns_client = client is None
        if not self.oc:
            logger.warning(
                "LAW_API_OC not set — requests will fail. "
                "Register at https://open.law.go.kr/ to get one."
            )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> LawGoKrClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def search_law(self, query: str, display: int = 20) -> dict[str, Any]:
        """Search the statute catalog by keyword."""
        params = {
            "OC": self.oc,
            "target": "law",
            "type": "JSON",
            "query": query,
            "display": display,
        }
        url = f"{self.base_url}/lawSearch.do"
        logger.info("law_search", query=query)
        resp = await self._client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
    async def get_law(self, mst: str | None = None, law_name: str | None = None) -> dict[str, Any]:
        """Fetch the full JSON body of a single law, by MST id or exact name."""
        if not mst and not law_name:
            raise ValueError("Pass either mst or law_name.")
        params: dict[str, Any] = {"OC": self.oc, "target": "law", "type": "JSON"}
        if mst:
            params["MST"] = mst
        if law_name:
            params["LM"] = law_name
        url = f"{self.base_url}/lawService.do"
        logger.info("law_fetch", mst=mst, law_name=law_name)
        resp = await self._client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


# List of target laws for the medical marketing domain. Edit as needed.
TARGET_LAWS: tuple[str, ...] = (
    "의료법",
    "의료기기법",
    "화장품법",
    "표시·광고의 공정화에 관한 법률",
    "건강기능식품에 관한 법률",
    "약사법",
)
