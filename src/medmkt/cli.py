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


@app.command()
def index_laws(
    granularity: str = typer.Option(
        "article", help="article | paragraph | item | all"
    ),
    collection: str | None = typer.Option(None, help="Qdrant collection name"),
) -> None:
    """Parse law JSON files and index into Qdrant."""
    setup_logging()
    s = get_settings()

    console.print("[bold]medmkt index-laws[/bold]")

    # 1. Parse
    from medmkt.rag.ingestion.parse import parse_all

    results = parse_all(s.laws_dir)
    if not results:
        console.print("[yellow]No law files to index.[/yellow]")
        raise typer.Exit(0)

    # 2. Chunk → nodes
    from medmkt.rag.ingestion.chunking import build_nodes, build_nodes_flat

    all_nodes = []
    for law_name, articles in results.items():
        if granularity == "all":
            nodes = build_nodes(articles)
        else:
            nodes = build_nodes_flat(articles, granularity=granularity)
        all_nodes.extend(nodes)
        console.print(f"  • {law_name}: {len(nodes)} nodes ({granularity})")

    console.print(f"[green]✓ Created {len(all_nodes)} nodes[/green]")

    # 3. Qdrant connection
    try:
        from qdrant_client import QdrantClient
        from llama_index.vector_stores.qdrant import QdrantVectorStore
    except ImportError as e:
        console.print(f"[red]✗[/red] Qdrant dependency missing: {e}")
        raise typer.Exit(1)

    col = collection or s.qdrant_collection
    client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)

    from medmkt.rag.retrieval.indexer import get_or_create_collection

    get_or_create_collection(client, col)
    vector_store = QdrantVectorStore(client=client, collection_name=col)

    # 4. Embedding model + indexing
    from medmkt.rag.retrieval.embedder import get_embed_model
    from medmkt.rag.retrieval.indexer import LawIndexer

    console.print("[dim]Loading embedding model (BAAI/bge-m3)...[/dim]")
    embed_model = get_embed_model(s)
    indexer = LawIndexer(embed_model=embed_model, vector_store=vector_store)
    indexer.build_index(all_nodes)

    console.print(
        f"[green]✓[/green] Indexed {len(all_nodes)} nodes → {col}"
    )


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    top_k: int = typer.Option(5, help="Number of results"),
    law_name: str | None = typer.Option(None, help="Filter by law name"),
    granularity: str | None = typer.Option(None, help="article | paragraph | item"),
    bm25_only: bool = typer.Option(False, help="BM25 only (no dense/reranker)"),
) -> None:
    """Search indexed laws with hybrid retrieval."""
    setup_logging()
    s = get_settings()

    # 1. Load nodes for BM25 (always needed)
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.rag.ingestion.chunking import build_nodes

    results = parse_all(s.laws_dir)
    if not results:
        console.print("[red]✗[/red] No law files found. Run 'medmkt fetch-laws' first.")
        raise typer.Exit(1)

    all_articles = [a for arts in results.values() for a in arts]
    nodes = build_nodes(all_articles)

    from medmkt.rag.retrieval.searcher import BM25Backend, HybridRetriever

    bm25 = BM25Backend(nodes)
    dense_backend = None

    # 2. Optional: Dense + Reranker
    if not bm25_only:
        try:
            from qdrant_client import QdrantClient
            from llama_index.vector_stores.qdrant import QdrantVectorStore
            from llama_index.core import VectorStoreIndex
            from llama_index.core.storage.storage_context import StorageContext
            from medmkt.rag.retrieval.embedder import get_embed_model
            from medmkt.rag.retrieval.searcher import DenseBackend, FlagReranker

            client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)
            vector_store = QdrantVectorStore(
                client=client, collection_name=s.qdrant_collection
            )
            storage_ctx = StorageContext.from_defaults(vector_store=vector_store)
            embed_model = get_embed_model(s)
            index = VectorStoreIndex.from_vector_store(
                vector_store, embed_model=embed_model  # type: ignore[arg-type]
            )
            dense_backend = DenseBackend(index=index, embed_model=embed_model)

            # Try reranker
            reranker = None
            try:
                reranker = FlagReranker(
                    model_name=s.reranker_model, hf_home=s.hf_home
                )
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            console.print(f"[yellow]Qdrant unavailable, BM25 only: {e}[/yellow]")
            reranker = None
    else:
        reranker = None

    # 3. Search
    filters: dict[str, str] = {}
    if law_name:
        filters["law_name"] = law_name
    if granularity:
        filters["granularity"] = granularity

    retriever = HybridRetriever(
        bm25=bm25,
        dense=dense_backend,
        reranker=reranker,
    )
    hits = retriever.retrieve(query, top_k=top_k, filters=filters or None)

    # 4. Display results
    console.print(f"\n[bold]검색: {query!r}[/bold] (결과 {len(hits)}건)\n")
    for i, nws in enumerate(hits, 1):
        meta = nws.node.metadata
        citation = meta.get("citation", "?")
        gran = meta.get("granularity", "?")
        score = f"{nws.score:.4f}" if nws.score is not None else "N/A"
        console.print(f"[{i}] [bold]{citation}[/bold] ({gran}) score={score}")
        snippet = nws.node.text[:120].replace("\n", " ")
        console.print(f"    {snippet}…\n")


@app.command()
def eval_retrieval(
    k: int = typer.Option(10, help="Top-k cutoff for metrics"),
    bm25_only: bool = typer.Option(False, help="Evaluate BM25 only (no hybrid)"),
    benchmark: str = typer.Option(
        "data/benchmarks/retrieval_eval.json",
        help="Path to benchmark file"
    ),
    output_dir: str = typer.Option("eval/reports", help="Output directory for JSON reports"),
) -> None:
    """Evaluate retrieval quality on benchmark queries."""
    setup_logging()
    from pathlib import Path

    s = get_settings()

    # 1. Load benchmark queries
    bench_path = Path(benchmark)
    if not bench_path.exists():
        console.print(f"[red]✗[/red] Benchmark not found: {benchmark}")
        raise typer.Exit(1)

    from eval.loader import load_eval_dataset
    try:
        queries = load_eval_dataset(bench_path)
    except Exception as e:
        console.print(f"[red]✗[/red] Failed to load benchmark: {e}")
        raise typer.Exit(1)

    console.print(f"[bold]Evaluation: {len(queries)} queries[/bold]")

    # 2. Parse laws and build nodes
    from medmkt.rag.ingestion.parse import parse_all
    from medmkt.rag.ingestion.chunking import build_nodes

    results = parse_all(s.laws_dir)
    if not results:
        console.print("[red]✗[/red] No law files found. Run 'medmkt fetch-laws' first.")
        raise typer.Exit(1)

    all_articles = [a for arts in results.values() for a in arts]
    nodes = build_nodes(all_articles)
    console.print(f"  • Loaded {len(nodes)} nodes from {len(results)} laws")

    # 3. Instantiate BM25
    from medmkt.rag.retrieval.searcher import BM25Backend, HybridRetriever

    bm25 = BM25Backend(nodes)
    retrievers = {"bm25": bm25}

    # 4. Optional: Hybrid retriever
    if not bm25_only:
        try:
            from qdrant_client import QdrantClient
            from llama_index.vector_stores.qdrant import QdrantVectorStore
            from llama_index.core import VectorStoreIndex
            from llama_index.core.storage.storage_context import StorageContext
            from medmkt.rag.retrieval.embedder import get_embed_model
            from medmkt.rag.retrieval.searcher import DenseBackend, FlagReranker

            client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)
            vector_store = QdrantVectorStore(
                client=client, collection_name=s.qdrant_collection
            )
            storage_ctx = StorageContext.from_defaults(vector_store=vector_store)
            embed_model = get_embed_model(s)
            index = VectorStoreIndex.from_vector_store(
                vector_store, embed_model=embed_model  # type: ignore[arg-type]
            )
            dense_backend = DenseBackend(index=index, embed_model=embed_model)

            reranker = None
            try:
                reranker = FlagReranker(
                    model_name=s.reranker_model, hf_home=s.hf_home
                )
            except Exception:  # noqa: BLE001
                pass

            hybrid = HybridRetriever(
                bm25=bm25,
                dense=dense_backend,
                reranker=reranker,
            )
            retrievers["hybrid"] = hybrid
            console.print("  • Initialized hybrid retriever")
        except Exception as e:  # noqa: BLE001
            console.print(f"[yellow]  • Qdrant unavailable: {e}[/yellow]")

    # 5. Run evaluation
    from eval.runner import compare_retrievers, save_report, print_report

    console.print(f"\n[bold]Evaluating {len(retrievers)} retriever(s) at k={k}[/bold]\n")

    reports = compare_retrievers(retrievers, queries, nodes, k=k)

    # 6. Print reports
    for name, report in reports.items():
        print_report(report, console)

    # 7. Save reports
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    for name, report in reports.items():
        saved_path = save_report(report, out_path)
        console.print(f"\n[green]✓[/green] Saved {name} report: {saved_path}")


@app.command()
def check_ad(
    copy: str = typer.Argument(..., help="검토할 광고 문구"),
    category: str | None = typer.Option(None, "--category", "-c", help="제품 카테고리 (medical/medical_device/cosmetic)"),
    top_k: int = typer.Option(10, "--top-k", help="검색 결과 수"),
    json_output: bool = typer.Option(False, "--json", help="JSON 형식으로 출력"),
) -> None:
    """광고 문구의 의료법 준수 여부를 검토합니다."""
    setup_logging()
    import time
    import json as json_module

    console.print(f"[bold]검토 중:[/bold] {copy!r}\n")

    start = time.time()

    try:
        from medmkt.agents.graph import get_compiled_graph

        graph = get_compiled_graph()

        initial_state = {"ad_copy": copy, "product_category": category or "unknown"}

        result = graph.invoke(initial_state)

    except Exception as e:
        console.print(f"[red]✗ 오류:[/red] {e}")
        raise typer.Exit(1)

    elapsed_ms = int((time.time() - start) * 1000)

    if json_output:
        report = result.get("report", {})
        console.print(json_module.dumps(report, ensure_ascii=False, indent=2))
        return

    # Rich 출력
    _print_check_result(result, elapsed_ms, console)


def _print_check_result(result: dict, elapsed_ms: int, console: Console) -> None:
    """Pretty-print check result with Rich formatting."""
    report = result.get("report", {})
    verdict = report.get("overall_verdict", "unknown")

    verdict_color = {"pass": "green", "warn": "yellow", "fail": "red"}.get(verdict, "gray")
    verdict_text = {
        "pass": "PASS ✓",
        "warn": "WARN ⚠",
        "fail": "FAIL ✗",
    }.get(verdict, "?")

    console.print(f"[{verdict_color}]{verdict_text}[/{verdict_color}] ({elapsed_ms}ms)\n")
    console.print(f"원본 문구: {report.get('copy', '')!r}\n")

    findings = report.get("findings", [])
    if findings:
        console.print(f"[red]위반 항목 {len(findings)}개[/red]:\n")
        for i, finding in enumerate(findings, 1):
            severity_color = {
                "high": "red",
                "medium": "yellow",
                "low": "cyan",
            }.get(finding.get("severity", ""), "gray")
            console.print(
                f"[{i}] [{severity_color}]{finding.get('severity', '?').upper()}[/{severity_color}] "
                f"— {finding.get('article_citation', '?')}"
            )
            console.print(f"    구절: {finding.get('span', '')!r}")
            console.print(f"    이유: {finding.get('rationale', '')}")
            if finding.get("suggested_fix"):
                console.print(f"    제안: {finding.get('suggested_fix')!r}")
            console.print()
    else:
        console.print("[green]문제 없음[/green] — 법령 위반 항목이 발견되지 않았습니다.\n")

    rewritten = report.get("rewritten_copy")
    if rewritten:
        console.print(f"[bold]수정된 문구:[/bold]\n{rewritten}\n")


if __name__ == "__main__":
    app()
