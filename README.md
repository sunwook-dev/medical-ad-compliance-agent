# Medical Marketing AI Assistant

> Korean medical/beauty advertising **compliance checker** + **ad creative generator**, built as a
> portfolio project targeting **TechLabs** (digital healthcare AdTech).
> Stack: LangGraph multi-agent + LlamaIndex hierarchical RAG + HuggingFace Korean embeddings +
> Ollama local inference + cloud LLM fallback + self-critic loop.

Status: **W1 / 12 — scaffolding**. FastAPI, settings, schemas, data-source client, Docker, tests all green.
Real agents and RAG land from W3 onward.

---

## Quick start on a fresh laptop

### 0. Prerequisites

Install once on any machine:

- [uv](https://docs.astral.sh/uv/) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Docker Desktop (or Docker Engine on Linux)
- Git

That is all. Python is pulled by `uv` automatically (pinned in `.python-version`).

### 1. Clone and configure

```bash
git clone <your-remote-url> medmkt && cd medmkt
cp .env.example .env
# edit .env: at minimum set LAW_API_OC (register at https://open.law.go.kr/)
```

### 2. Choose a path

#### Path A — local venv (fastest feedback loop)

```bash
make install           # uv venv + editable install
make test              # smoke tests
make dev               # FastAPI on http://localhost:8000
```

Open http://localhost:8000/docs for the Swagger UI.

#### Path B — containers (matches prod, same on any OS)

```bash
make docker-up         # api + qdrant
make docker-up-all     # + ollama (pulls ~5GB on first run)
make docker-logs
```

---

## Repo layout

```
medmkt/
├── apps/
│   ├── api/                 # FastAPI server (inspect / generate endpoints)
│   └── web/                 # (reserved) Next.js demo UI — W10
├── src/medmkt/
│   ├── agents/              # LangGraph agents — W5-W8
│   ├── config/              # pydantic-settings Settings
│   ├── data_sources/        # law.go.kr client, ad-screening scrapers
│   ├── rag/
│   │   ├── ingestion/       # fetch + chunk + index
│   │   └── retrieval/       # hybrid search (BM25 + dense + reranker)
│   ├── schemas/             # LawArticle, RegulationCase, ViolationReport
│   └── utils/               # structlog setup, helpers
├── data/
│   ├── laws/                # raw law JSON (gitignored)
│   ├── cases/               # scraped violation cases (gitignored)
│   └── benchmarks/          # 100-item eval set (committed)
├── eval/                    # benchmark runners + reports
├── infra/                   # Dockerfile, Fly config (later)
├── tests/
├── scripts/
└── pyproject.toml
```

Everything large, downloadable, or secret is gitignored. The repo is small and portable —
cloning on a new machine and running `make install` reproduces the full dev environment.

## Moving between laptops

1. `git push` from the old machine.
2. On the new machine: install uv + Docker, clone, copy `.env`, `make install`, `make test`.
3. For LLM state (Ollama models, HF embeddings) — these are cached under `models_cache/` and
   `~/.ollama/`, both gitignored. On first run they'll redownload. No project code changes needed.

Secrets travel only in `.env`; the rest is reproducible from Git.

## Roadmap

- [x] W1 — scaffolding (this commit)
- [ ] W2 — law fetch + hierarchical chunking
- [ ] W3 — hybrid retriever (BM25 + bge-m3 + reranker)
- [ ] W4 — retrieval eval
- [ ] W5 — Violation Detector agent
- [ ] W6 — Rewriter + Self-Critic loop
- [ ] W7 — Persona + Copy Generator (sub project)
- [ ] W8 — Full LangGraph workflow
- [ ] W9 — 100-item benchmark, F1 + citation accuracy
- [ ] W10 — Web UI
- [ ] W11 — Deploy + demo video
- [ ] W12 — Portfolio deck + blog post

## License

MIT
