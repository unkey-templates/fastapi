from httpx2 import AsyncClient


async def register(
    client: AsyncClient,
    email: str = "ada@example.com",
    password: str = "correct-horse",
    display_name: str = "Ada",
) -> str:
    response = await client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    assert isinstance(token, str)
    return token


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_collection(client: AsyncClient, token: str, name: str = "Reading") -> str:
    response = await client.post(
        "/v1/collections",
        headers=auth(token),
        json={"name": name, "description": f"{name} list"},
    )
    assert response.status_code == 201, response.text
    collection_id = response.json()["id"]
    assert isinstance(collection_id, str)
    return collection_id
