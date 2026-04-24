"""Typer CLI: `medmkt <command>`."""

from __future__ import annotations

import asyncio

import typer
from rich.console import Console

from medmkt.config import get_settings
from medmkt.utils import setup_logging

app = typer.Typer(help="Medical Marketing AI Assistant — command line.")
console = Console()


@app.command()
def info() -> None:
    """Show resolved runtime settings (useful when verifying a new machine)."""
    setup_logging()
    s = get_settings()
    console.print("[bold]medmkt settings[/bold]")
    for key in (
        "app_env",
        "ollama_base_url",
        "ollama_model",
        "cloud_model",
        "embedding_model",
        "qdrant_url",
        "law_api_oc",
        "data_dir",
    ):
        value = getattr(s, key)
        console.print(f"  {key} = {value}")


@app.command()
def fetch_laws() -> None:
    """Pull target statutes from law.go.kr into data/laws/."""
    from medmkt.rag.ingestion.laws import main as ingest_main

    asyncio.run(ingest_main())


if __name__ == "__main__":
    app()
