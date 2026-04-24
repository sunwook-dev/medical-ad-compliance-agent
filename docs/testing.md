# Testing & Harness Engineering

This project applies **harness engineering** principles to ensure code is testable, maintainable, and resilient.

## Core principles

### 1. Dependency injection
Dependencies are injected, not hardcoded. This allows tests to swap in mocks or fakes without touching production code.

**Example: `LawGoKrClient`**
```python
# ✓ Testable: inject mock client
client = LawGoKrClient(oc="test", client=mock_http_client)

# Instead of: hardcoding httpx.AsyncClient inside __init__
```

### 2. Test doubles (mocks, stubs, fakes)
Use `AsyncMock`, `MagicMock`, fixtures to avoid external dependencies (HTTP calls, file I/O) during tests.

**Example: `test_law_go_kr.py`**
```python
@pytest.fixture
def mock_client() -> AsyncMock:
    return AsyncMock(spec=httpx.AsyncClient)

@pytest.mark.asyncio
async def test_search_law(law_client_with_mock):
    # Test runs without hitting actual law.go.kr API
```

### 3. Separation of concerns
Business logic is isolated from presentation (CLI, API routes). This makes logic testable without spinning up servers.

**Example: `cli.py`**
```python
# CLI is thin wrapper around parse_all
# Test parse_all directly, not through CLI
@patch("medmkt.cli.parse_all")
def test_parse_laws_summary(mock_parse_all):
    # ... test business logic in isolation
```

### 4. Fixture-based test setup
Use `conftest.py` fixtures to avoid duplication and share test data across modules.

**Example: `conftest.py`**
```python
@pytest.fixture()
def law_sample_payload() -> dict:
    return json.loads((FIXTURES / "law_sample.json").read_text())
```

## Test structure

### Unit tests
- `test_law_go_kr.py` — API client (mocked HTTP)
- `test_parse.py` — JSON parsing (isolated, no I/O)
- `test_chunking.py` — Chunker logic (no LLM calls)
- `test_cli.py` — CLI commands (mocked dependencies)

### Integration tests
- `test_smoke.py` — End-to-end FastAPI health checks

## Running tests

```bash
make test                 # Run all tests
make lint               # Check code style
make type              # Run type checker
```

## Adding new tests

1. **Unit test template**
   - One class per function/class
   - Use fixtures for setup
   - Mock all external I/O

2. **Mocking pattern**
   ```python
   from unittest.mock import AsyncMock, MagicMock, patch

   @pytest.fixture
   def mock_service():
       return MagicMock(spec=RealService)

   @patch("module.external_call")
   def test_something(mock_call, mock_service):
       # test without external I/O
   ```

3. **CLI tests**
   ```python
   from typer.testing import CliRunner

   def test_command():
       runner = CliRunner()
       result = runner.invoke(app, ["cmd", "arg"])
       assert result.exit_code == 0
   ```

## When to use each pattern

| Pattern | Use case | Example |
|---------|----------|---------|
| `@pytest.fixture()` | Shared setup (data, mocks) | `law_sample_payload`, `mock_client` |
| `@patch()` | Replace function/method for a test | `@patch("medmkt.cli.parse_all")` |
| `MagicMock` | Sync function mock | Settings, file system |
| `AsyncMock` | Async function mock | HTTP client, database calls |
| `conftest.py` | Project-wide fixtures | Law sample JSON, common mocks |

## Coverage and CI

Currently, tests are run locally before commits. Future: GitHub Actions CI will run tests on every push.

```yaml
# Future: .github/workflows/test.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v2
      - run: uv pip install -e ".[dev]"
      - run: uv run pytest --cov
```
