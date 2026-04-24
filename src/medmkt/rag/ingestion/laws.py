"""Fetch target laws from law.go.kr and persist raw JSON to data/laws/.

Run:
    uv run python -m medmkt.rag.ingestion.laws

Parsing into structured LawArticle objects happens in a later W2 step.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from medmkt.config import get_settings
from medmkt.data_sources.law_go_kr import TARGET_LAWS, LawGoKrClient
from medmkt.utils import get_logger, setup_logging

logger = get_logger(__name__)


def _slugify(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]+", "_", name).strip("_")


async def fetch_and_save(client: LawGoKrClient, law_name: str, out_dir: Path) -> Path | None:
    try:
        payload = await client.get_law(law_name=law_name)
    except Exception as e:  # noqa: BLE001
        logger.error("fetch_failed", law=law_name, error=str(e))
        return None

    out_path = out_dir / f"{_slugify(law_name)}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("saved", law=law_name, path=str(out_path))
    return out_path


async def main() -> None:
    setup_logging()
    settings = get_settings()
    out_dir = settings.laws_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    async with LawGoKrClient() as client:
        for law in TARGET_LAWS:
            await fetch_and_save(client, law, out_dir)


if __name__ == "__main__":
    asyncio.run(main())
