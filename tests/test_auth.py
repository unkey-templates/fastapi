import jwt
from httpx2 import AsyncClient

from tests.helpers import auth, register


async def test_register_login_and_me(client: AsyncClient) -> None:
    registered = await client.post(
        "/v1/auth/register",
        json={"email": "Ada@Example.com", "password": "correct-horse", "display_name": "Ada"},
    )
    assert registered.status_code == 201
    body = registered.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "ada@example.com"
    assert body["user"]["display_name"] == "Ada"
    assert "password" not in body["user"]

    me = await client.get("/v1/auth/me", headers=auth(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == body["user"]["id"]

    logged_in = await client.post(
        "/v1/auth/login",
        json={"email": "ada@example.com", "password": "correct-horse"},
    )
    assert logged_in.status_code == 200
    assert logged_in.json()["user"]["email"] == "ada@example.com"


async def test_duplicate_email_is_conflict(client: AsyncClient) -> None:
    await register(client, email="ada@example.com")
    again = await client.post(
        "/v1/auth/register",
        json={"email": "ada@example.com", "password": "another-password"},
    )
    assert again.status_code == 409
    assert again.headers["content-type"].startswith("application/problem+json")
    assert again.json()["status"] == 409


async def test_login_and_missing_token_are_unauthorized(client: AsyncClient) -> None:
    await register(client, email="ada@example.com")
    wrong = await client.post(
        "/v1/auth/login",
        json={"email": "ada@example.com", "password": "not-the-password"},
    )
    missing_user = await client.post(
        "/v1/auth/login",
        json={"email": "missing@example.com", "password": "not-the-password"},
    )
    anonymous = await client.get("/v1/auth/me")
    assert wrong.status_code == 401
    assert missing_user.status_code == 401
    assert wrong.json()["detail"] == missing_user.json()["detail"]
    assert anonymous.status_code == 401
    assert anonymous.headers["www-authenticate"].startswith("Bearer")
    assert anonymous.json()["type"].endswith("#unauthorized")


async def test_expired_token_is_unauthorized(client: AsyncClient) -> None:
    token = await register(client)
    payload = jwt.decode(token, options={"verify_signature": False})
    payload["exp"] = 1
    expired = jwt.encode(
        payload, "test-jwt-secret-that-is-at-least-32-characters", algorithm="HS256"
    )
    response = await client.get("/v1/auth/me", headers=auth(expired))
    assert response.status_code == 401


async def test_register_validation_is_problem_json(client: AsyncClient) -> None:
    response = await client.post(
        "/v1/auth/register",
        json={"email": "not-an-email", "password": "short"},
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert set(body) == {"type", "title", "status", "detail", "instance", "request_id", "errors"}
    assert body["status"] == 422
    assert body["instance"] == "/v1/auth/register"
    assert body["errors"]
    assert response.headers["x-request-id"] == body["request_id"]
    joined = " ".join(item["pointer"] for item in body["errors"])
    assert "email" in joined or "password" in joined


async def test_wrong_method_uses_a_documented_problem_type(client: AsyncClient) -> None:
    response = await client.delete("/v1/auth/me")
    assert response.status_code == 405
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["title"] == "Method not allowed"
    assert body["type"].endswith("#method-not-allowed")


def test_every_problem_slug_has_a_docs_anchor() -> None:
    """`type` must resolve to a heading in docs/problems.md."""
    from pathlib import Path

    from app.errors import _TITLES

    headings = {
        line.removeprefix("## ").strip()
        for line in Path("docs/problems.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    }
    slugs = {slug for _title, slug in _TITLES.values()} | {"error"}
    assert slugs <= headings, slugs - headings
