import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def law_sample_payload() -> dict:
    return json.loads((FIXTURES / "law_sample.json").read_text(encoding="utf-8"))


@pytest.fixture()
def law_sample_path() -> Path:
    return FIXTURES / "law_sample.json"
