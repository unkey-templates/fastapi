from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, select

from app.api.common import ensure_collection_name, owned_collection, touch
from app.deps import CurrentUser, SessionDep
from app.errors import conflict
from app.models import Bookmark, Collection
from app.pagination import cursor_predicate, like_pattern, slice_page
from app.schemas import CollectionCreate, CollectionRead, CollectionUpdate, Page, changes

router = APIRouter(prefix="/v1/collections", tags=["Collections"])


def to_collection_read(row: Collection, bookmark_count: int) -> CollectionRead:
    return CollectionRead(
        id=row.id,
        name=row.name,
        description=row.description,
        bookmark_count=bookmark_count,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _count(session: SessionDep, collection_id: UUID) -> int:
    value = await session.scalar(
        select(func.count()).select_from(Bookmark).where(Bookmark.collection_id == collection_id)
    )
    return int(value or 0)


@router.post("", status_code=201)
async def create_collection(
    body: CollectionCreate, user: CurrentUser, session: SessionDep
) -> CollectionRead:
    await ensure_collection_name(session, user, body.name)
    row = Collection(user_id=user.id, name=body.name, description=body.description)
    session.add(row)
    await session.commit()
    return to_collection_read(row, 0)


@router.get("")
async def list_collections(
    user: CurrentUser,
    session: SessionDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Page[CollectionRead]:
    stmt = select(Collection).where(Collection.user_id == user.id)
    predicate = cursor_predicate(Collection.created_at, Collection.id, cursor)
    if predicate is not None:
        stmt = stmt.where(predicate)
    if q and q.strip():
        pattern = like_pattern(q.strip())
        stmt = stmt.where(
            func.coalesce(Collection.name, "").ilike(pattern, escape="\\")
            | func.coalesce(Collection.description, "").ilike(pattern, escape="\\")
        )
    stmt = stmt.order_by(Collection.created_at.desc(), Collection.id.desc()).limit(limit + 1)
    rows = list((await session.scalars(stmt)).all())
    page, next_cursor, has_more = slice_page(rows, limit)
    counts = await _counts(session, [row.id for row in page])
    return Page(
        items=[to_collection_read(row, counts.get(row.id, 0)) for row in page],
        next_cursor=next_cursor,
        has_more=has_more,
    )


@router.get("/{collection_id}")
async def get_collection(
    collection_id: UUID, user: CurrentUser, session: SessionDep
) -> CollectionRead:
    row = await owned_collection(session, user, collection_id)
    return to_collection_read(row, await _count(session, row.id))


@router.patch("/{collection_id}")
async def update_collection(
    collection_id: UUID,
    body: CollectionUpdate,
    user: CurrentUser,
    session: SessionDep,
) -> CollectionRead:
    row = await owned_collection(session, user, collection_id)
    data = changes(body)
    if "name" in data and isinstance(data["name"], str):
        await ensure_collection_name(session, user, data["name"], ignore_id=row.id)
        row.name = data["name"]
    if "description" in data:
        description = data["description"]
        row.description = description if isinstance(description, str) else None
    if data:
        touch(row)
    count = await _count(session, row.id)
    await session.commit()
    return to_collection_read(row, count)


@router.delete("/{collection_id}", status_code=204)
async def delete_collection(
    collection_id: UUID, user: CurrentUser, session: SessionDep
) -> Response:
    row = await owned_collection(session, user, collection_id)
    if await _count(session, row.id):
        raise conflict("Delete the bookmarks in this collection before deleting it.")
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)


async def _counts(session: SessionDep, ids: list[UUID]) -> dict[UUID, int]:
    if not ids:
        return {}
    result = await session.execute(
        select(Bookmark.collection_id, func.count())
        .where(Bookmark.collection_id.in_(ids))
        .group_by(Bookmark.collection_id)
    )
    return {collection_id: int(count) for collection_id, count in result.all()}
