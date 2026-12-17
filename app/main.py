from datetime import UTC, datetime
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.config import Settings, load_settings


class RootResponse(BaseModel):
    message: str
    region: str
    deployment_id: str | None
    time: datetime


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or load_settings()
    app = FastAPI(title="FastAPI on Unkey", version="1.0.0")

    @app.get("/")
    def root() -> RootResponse:
        return RootResponse(
            message="FastAPI on Unkey",
            region=config.region,
            deployment_id=config.deployment_id,
            time=datetime.now(UTC),
        )

    # Unkey's health check probes this. Keep it cheap: check the process, not your database.
    @app.get("/healthz")
    def healthz() -> Health:
        return Health()

    @app.post("/items", status_code=201)
    def create_item(item: Item) -> Item:
        return item

    return app


app = create_app()
