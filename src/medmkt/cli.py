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


@app.command()
def parse_laws() -> None:
    """Parse raw law JSON files into structured LawArticle objects."""
    setup_logging()
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.utils import get_logger

    logger = get_logger(__name__)
    s = get_settings()

    if not s.laws_dir.exists():
        console.print("[red]✗[/red] No law files found. Run [bold]medmkt fetch-laws[/bold] first.")
        raise typer.Exit(1)

    results = parse_all(s.laws_dir)
    if not results:
        console.print("[yellow]No law files to parse.[/yellow]")
        return

    total_articles = sum(len(arts) for arts in results.values())
    total_laws = len(results)
    console.print(f"[green]✓[/green] Parsed {total_laws} laws into {total_articles} articles")
    for law_name, articles in results.items():
        article_count = sum(1 for a in articles if a.granularity == "article")
        console.print(f"  • {law_name}: {article_count} articles")


@app.command()
def show_article(
    law_name: str = typer.Argument(..., help="Law name (e.g., 의료법)"),
    article_no: str = typer.Argument(..., help="Article number (e.g., 제56조)"),
) -> None:
    """Display a specific article with full context."""
    setup_logging()
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.utils import get_logger

    logger = get_logger(__name__)
    s = get_settings()

    results = parse_all(s.laws_dir)

    law_articles = results.get(law_name.replace("_", ""))
    if not law_articles:
        # Try fuzzy matching on law name
        for key in results:
            if key.replace("_", "") == law_name.replace("_", ""):
                law_articles = results[key]
                law_name = key
                break

    if not law_articles:
        console.print(f"[red]✗[/red] Law not found: {law_name}")
        raise typer.Exit(1)

    article = next(
        (a for a in law_articles
         if a.granularity == "article" and a.article_no == article_no),
        None
    )

    if not article:
        console.print(f"[red]✗[/red] Article not found: {law_name} {article_no}")
        console.print(f"\nAvailable articles in {law_name}:")
        articles_list = {a.article_no for a in law_articles if a.granularity == "article"}
        for art_no in sorted(articles_list):
            console.print(f"  • {art_no}")
        raise typer.Exit(1)

    console.print(f"[bold]{article.citation}[/bold]")
    if article.title:
        console.print(f"[dim]{article.title}[/dim]")
    if article.hierarchy_path:
        console.print(f"[dim]위치: {article.hierarchy_path}[/dim]")
    console.print()
    console.print(article.text)


if __name__ == "__main__":
    app()
