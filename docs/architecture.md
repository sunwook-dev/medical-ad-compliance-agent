# Architecture

## High-level flow

```
            ┌──────────────────┐
            │   Ad copy input  │
            └────────┬─────────┘
                     ▼
         ┌─────────────────────────┐
         │  Category Classifier    │   medical / device / cosmetic / food
         └────────┬────────────────┘
                  ▼
         ┌─────────────────────────┐
         │  Violation Detector     │
         │  (LangGraph node)       │
         │                         │
         │   ↓ Hierarchical RAG    │
         │   L1 statutes (article) │
         │   L2 cases              │
         │   L3 guidelines         │
         │   Hybrid: BM25 + bge-m3 │
         │   + bge-reranker-v2     │
         └────────┬────────────────┘
                  ▼
         ┌─────────────────────────┐
         │  Evidence Citer         │   pin each finding to an article
         └────────┬────────────────┘
                  ▼
         ┌─────────────────────────┐
         │  Rewriter               │   generate safe alternative
         └────────┬────────────────┘
                  ▼
         ┌─────────────────────────┐
         │  Self-Critic (loop)     │   re-run detector on rewrite
         │  pass? yes → emit       │
         │        no  → retry ≤N   │
         └────────┬────────────────┘
                  ▼
            ViolationReport (JSON)
```

## Technology choices

| Layer | Choice | Reason |
|---|---|---|
| Orchestration | LangGraph | Graph + state + loops, production standard in 2026 |
| Retrieval | LlamaIndex + Qdrant | Hierarchical chunking + hybrid search |
| Embeddings | `BAAI/bge-m3` | Multilingual, strong KR performance |
| Reranker | `BAAI/bge-reranker-v2-m3` | Cross-encoder precision lift |
| Local LLM | Ollama + `qwen2.5:7b-instruct` | Korean-capable, runs on M-series laptops |
| Cloud fallback | `gpt-4o-mini` / `claude-haiku` | Cost-effective, strong structured output |
| API | FastAPI | Async, OpenAPI, easy Docker |
| Vector DB | Qdrant | Rust-fast, hybrid built in, portable |
| Observability | LangSmith | Free tier, native LangGraph tracing |

## Chunking strategy (W2)

- Statutes split on `제N조` boundaries; `제N항`, `제N호` become children.
- Parent metadata (`법령명`, `편 / 장 / 절`) attached to each leaf chunk for citation.
- Violation cases stored as triples: `(광고 문구, 위반 조항, 사유)`.
- Guidelines chunked by section with heading hierarchy preserved.

## Eval methodology (W9)

- 100-item test set: 40 clear violations, 30 clean, 20 grey-area, 10 edge cases.
- Metrics: precision, recall, F1, citation accuracy, FPR, rewrite-pass rate, latency p50/p95, cost.
- Baselines: pure LLM (no RAG) · RAG without self-critic · full system.
- All runs tracked in LangSmith with per-stage traces.
