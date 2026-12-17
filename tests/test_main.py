from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

client = TestClient(create_app(Settings(port=8080, region="test-region", deployment_id="d_test")))


def test_root_returns_region() -> None:
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["message"] == "FastAPI on Unkey"
    assert body["region"] == "test-region"
    assert body["deployment_id"] == "d_test"


def test_healthz_returns_ok() -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_create_item_validates_input() -> None:
    ok = client.post("/items", json={"name": "widget", "price": 9.5})
    assert ok.status_code == 201
    assert ok.json() == {"name": "widget", "price": 9.5}

    bad = client.post("/items", json={"name": "", "price": -1})
    assert bad.status_code == 422


def test_root_main_exports_app() -> None:
    import main
    from app.main import app as package_app

    assert main.app is package_app


def test_openapi_schema_is_served() -> None:
    res = client.get("/openapi.json")
    assert res.status_code == 200
    assert res.json()["info"]["title"] == "FastAPI on Unkey"
