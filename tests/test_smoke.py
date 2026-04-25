"""Smoke tests for the FastAPI application."""

from __future__ import annotations

from unittest.mock import MagicMock, patch


def test_health():
    from apps.api.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_inspect_returns_violation_report():
    """POST /inspect returns a valid ViolationReport JSON."""
    from apps.api.main import app
    from fastapi.testclient import TestClient

    mock_result = {
        "report": {
            "copy": "100% 완치 보장",
            "product_category": "medical",
            "findings": [],
            "overall_verdict": "pass",
            "rewritten_copy": None,
            "evaluated_with": "test-model",
            "rewrite_attempts": None,
            "latency_ms": None,
            "token_usage": None,
        }
    }

    mock_graph = MagicMock()
    mock_graph.invoke.return_value = mock_result

    with patch("medmkt.agents.graph.get_compiled_graph", return_value=mock_graph):
        client = TestClient(app)
        resp = client.post("/inspect", json={"copy": "100% 완치 보장"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["copy"] == "100% 완치 보장"
    assert body["overall_verdict"] == "pass"
    assert "findings" in body


def test_generate_returns_generative_report():
    """POST /generate returns a valid GenerativeReport JSON."""
    from apps.api.main import app
    from fastapi.testclient import TestClient

    mock_result = {
        "report": {
            "product_name": "스마일라식",
            "product_category": "medical",
            "persona_name": "30대 직장인",
            "total_generated": 2,
            "compliant_variants": [
                {
                    "headline": "빠른 회복",
                    "body": "당일 수술 후 다음 날 복귀",
                    "cta": "상담 예약",
                    "full_text": "빠른 회복\n\n당일 수술 후 다음 날 복귀\n\n상담 예약",
                }
            ],
            "violating_variants": [],
            "generated_with": "test-model",
            "latency_ms": None,
        }
    }

    mock_graph = MagicMock()
    mock_graph.invoke.return_value = mock_result

    with patch("medmkt.agents.creative_graph.get_compiled_creative_graph", return_value=mock_graph):
        client = TestClient(app)
        resp = client.post(
            "/generate",
            json={
                "product_name": "스마일라식",
                "product_category": "medical",
                "key_benefits": ["무통증", "당일 회복"],
                "persona": {
                    "name": "30대 직장인",
                    "age_range": "30-39",
                    "concerns": ["빠른 회복"],
                    "tone": "전문적인",
                },
                "num_variants": 2,
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["product_name"] == "스마일라식"
    assert "compliant_variants" in body
    assert "violating_variants" in body


def test_settings_load():
    from medmkt.config import get_settings

    s = get_settings()
    assert s.app_env in {"dev", "staging", "prod"}
    assert s.project_root.is_dir()
    assert s.data_dir.name == "data"
