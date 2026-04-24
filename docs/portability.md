# Portability checklist

This project is designed to survive a laptop swap. Checklist for moving machines:

## Before swapping

1. `git status` — commit or stash any in-flight work.
2. `git push` every branch you care about.
3. Back up `.env` separately (e.g. 1Password) — it is gitignored on purpose.
4. If you built a meaningful Qdrant index, export it:
   ```bash
   docker compose exec qdrant tar czf - /qdrant/storage > qdrant_backup.tgz
   ```
   Otherwise, re-ingestion takes < 10 min on any machine.

## On the new laptop

1. Install [uv](https://docs.astral.sh/uv/) and Docker Desktop.
2. Clone the repo.
3. Restore `.env` from backup, or re-copy `.env.example` → `.env` and refill.
4. `make install` — uv creates the venv and pulls deps.
5. `make test` — must be green before continuing.
6. `make info` — prints resolved settings; verify `law_api_oc`, `data_dir`, `qdrant_url`.
7. (Optional) Restore Qdrant:
   ```bash
   make docker-up
   docker compose exec -T qdrant tar xzf - -C / < qdrant_backup.tgz
   ```
8. `make fetch-laws` — pulls fresh statute data into `data/laws/` if not restored.

## What lives where

| Artifact | Location | Moves with git? | Notes |
|---|---|---|---|
| Code | `src/`, `apps/`, `tests/` | ✅ | |
| Settings schema | `src/medmkt/config/settings.py` | ✅ | |
| Secrets | `.env` | ❌ | Back up separately |
| Raw data (laws, cases) | `data/laws/`, `data/cases/` | ❌ | Re-fetchable |
| Benchmark set | `data/benchmarks/` | ✅ | Hand-curated, committed |
| Vector index | `qdrant_storage/` (docker volume) | ❌ | Rebuild or restore |
| HF model cache | `models_cache/` | ❌ | Redownloads on first use |
| Ollama models | `~/.ollama/` | ❌ | Re-pull on first use |

## If you swap OS (mac → Linux or vice versa)

- Docker path works identically; the API container is identical.
- For local venv path, `torch` wheel differs by platform but `uv` handles selection.
- No hard-coded paths exist; all paths derived from `pathlib.Path` and settings.
