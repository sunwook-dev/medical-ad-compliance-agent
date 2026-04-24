from fastapi.testclient import TestClient


def test_health():
    from apps.api.main import app

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_inspect_stub():
    from apps.api.main import app

    client = TestClient(app)
    resp = client.post("/inspect", json={"copy": "100% 완치 보장"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["copy"] == "100% 완치 보장"
    assert body["overall_verdict"] == "pass"  # stub returns pass; real agent will flag this
    assert body["evaluated_with"] == "stub-v0"


def test_settings_load():
    from medmkt.config import get_settings

    s = get_settings()
    assert s.app_env in {"dev", "staging", "prod"}
    assert s.project_root.is_dir()
    assert s.data_dir.name == "data"
