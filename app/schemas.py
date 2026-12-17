import re
import uuid
from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.errors import validation_problem

_TAG_NAME = re.compile(r"[a-z0-9]+(?:[ -][a-z0-9]+)*")
_CLEARABLE = {"description", "notes"}


def normalize_tag(value: str) -> str:
    name = " ".join(value.strip().lower().split())
    if not 1 <= len(name) <= 40 or _TAG_NAME.fullmatch(name) is None:
        raise ValueError("Tags use 1 to 40 letters, numbers, spaces, and hyphens.")
    return name


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None
    has_more: bool


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    user: UserRead


class CollectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class CollectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class CollectionRead(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    bookmark_count: int
    created_at: datetime
    updated_at: datetime


class TagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return normalize_tag(value)


class TagUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return normalize_tag(value)


class TagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime


class BookmarkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: AnyHttpUrl
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=20000)
    collection_id: uuid.UUID
    tags: list[str] = Field(default_factory=list, max_length=30)
    is_favorite: bool = False

    @field_validator("url")
    @classmethod
    def limit_url(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if len(str(value)) > 2048:
            raise ValueError("URL must be at most 2048 characters.")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped

    @field_validator("description", "notes")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str]) -> list[str]:
        return _dedupe_tags(value)


class BookmarkUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: AnyHttpUrl | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=20000)
    collection_id: uuid.UUID | None = None
    tags: list[str] | None = Field(default=None, max_length=30)
    is_favorite: bool | None = None

    @field_validator("url")
    @classmethod
    def limit_url(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and len(str(value)) > 2048:
            raise ValueError("URL must be at most 2048 characters.")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped

    @field_validator("description", "notes")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _dedupe_tags(value)


class BookmarkRead(BaseModel):
    id: uuid.UUID
    url: str
    title: str
    description: str | None
    notes: str | None
    collection_id: uuid.UUID
    tags: list[str]
    is_favorite: bool
    created_at: datetime
    updated_at: datetime


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=20000)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=20000)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Must not be blank.")
        return stripped


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bookmark_id: uuid.UUID
    body: str
    created_at: datetime
    updated_at: datetime


class RootResponse(BaseModel):
    name: str
    version: str
    docs: str
    redoc: str
    openapi: str
    health: str
    port: int
    region: str
    deployment_id: str | None


class HealthResponse(BaseModel):
    status: str
    database: str


def changes(model: BaseModel) -> dict[str, object]:
    data = model.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is None and key not in _CLEARABLE:
            raise validation_problem(f"{key} cannot be null.", f"/body/{key}")
    return data


def _dedupe_tags(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        name = normalize_tag(raw)
        if name not in seen:
            seen.add(name)
            cleaned.append(name)
    return cleaned
