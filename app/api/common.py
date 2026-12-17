import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import conflict, not_found, validation_problem
from app.models import Bookmark, Collection, Note, Tag, User
from app.schemas import normalize_tag


async def owned_collection(
    session: AsyncSession, user: User, collection_id: uuid.UUID
) -> Collection:
    row = await session.get(Collection, collection_id)
    if row is None or row.user_id != user.id:
        raise not_found("Collection was not found.")
    return row


async def owned_bookmark(session: AsyncSession, user: User, bookmark_id: uuid.UUID) -> Bookmark:
    row = await session.get(Bookmark, bookmark_id)
    if row is None or row.user_id != user.id:
        raise not_found("Bookmark was not found.")
    return row


async def owned_tag(session: AsyncSession, user: User, tag_id: uuid.UUID) -> Tag:
    row = await session.get(Tag, tag_id)
    if row is None or row.user_id != user.id:
        raise not_found("Tag was not found.")
    return row


async def owned_note(session: AsyncSession, user: User, note_id: uuid.UUID) -> Note:
    row = await session.get(Note, note_id)
    if row is None or row.user_id != user.id:
        raise not_found("Note was not found.")
    return row


async def ensure_collection_name(
    session: AsyncSession,
    user: User,
    name: str,
    *,
    ignore_id: uuid.UUID | None = None,
) -> None:
    existing = await session.scalar(
        select(Collection).where(
            Collection.user_id == user.id,
            func.lower(Collection.name) == name.lower(),
        )
    )
    if existing is not None and existing.id != ignore_id:
        raise conflict("A collection with this name already exists.")


async def ensure_tag_name(
    session: AsyncSession,
    user: User,
    name: str,
    *,
    ignore_id: uuid.UUID | None = None,
) -> None:
    existing = await session.scalar(select(Tag).where(Tag.user_id == user.id, Tag.name == name))
    if existing is not None and existing.id != ignore_id:
        raise conflict("A tag with this name already exists.")


async def resolve_tags(session: AsyncSession, user: User, names: list[str]) -> list[Tag]:
    """Return the user's tags for these names, creating the ones that are new.

    Reading first and inserting the misses would reject a bookmark whenever two
    requests name the same new tag at once: one insert wins and the other hits
    uq_tags_user_name, which the caller reports as 409. An upsert makes the
    insert idempotent, and the read that follows sees whichever row won.
    """
    if not names:
        return []
    now = datetime.now(UTC)
    await session.execute(
        pg_insert(Tag).on_conflict_do_nothing(index_elements=["user_id", "name"]),
        [
            {
                "id": uuid.uuid4(),
                "user_id": user.id,
                "name": name,
                "created_at": now,
                "updated_at": now,
            }
            for name in names
        ],
    )
    rows = (
        await session.scalars(select(Tag).where(Tag.user_id == user.id, Tag.name.in_(names)))
    ).all()
    by_name = {tag.name: tag for tag in rows}
    return [by_name[name] for name in names if name in by_name]


def parse_tag_filter(value: str) -> str:
    try:
        return normalize_tag(value)
    except ValueError as exc:
        raise validation_problem(str(exc), "/query/tag") from exc


def touch(row: Collection | Bookmark | Tag | Note) -> None:
    row.updated_at = datetime.now(UTC)
