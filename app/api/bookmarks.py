import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, select

from app.api.common import owned_bookmark, owned_collection, parse_tag_filter, resolve_tags, touch
from app.deps import CurrentUser, SessionDep
from app.models import Bookmark, Tag, bookmark_tags
from app.pagination import cursor_predicate, like_pattern, slice_page
from app.schemas import BookmarkCreate, BookmarkRead, BookmarkUpdate, Page, changes

router = APIRouter(prefix="/v1/bookmarks", tags=["Bookmarks"])


def to_bookmark_read(row: Bookmark) -> BookmarkRead:
    return BookmarkRead(
        id=row.id,
        url=row.url,
        title=row.title,
        description=row.description,
        notes=row.notes,
        collection_id=row.collection_id,
        tags=sorted(tag.name for tag in row.tags),
        is_favorite=row.is_favorite,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("", status_code=201)
async def create_bookmark(
    body: BookmarkCreate, user: CurrentUser, session: SessionDep
) -> BookmarkRead:
    await owned_collection(session, user, body.collection_id)
    row = Bookmark(
        user_id=user.id,
        collection_id=body.collection_id,
        url=str(body.url),
        title=body.title,
        description=body.description,
        notes=body.notes,
        is_favorite=body.is_favorite,
    )
    row.tags = await resolve_tags(session, user, body.tags)
    session.add(row)
    await session.commit()
    return to_bookmark_read(row)


@router.get("")
async def list_bookmarks(
    user: CurrentUser,
    session: SessionDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    collection_id: Annotated[uuid.UUID | None, Query()] = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
    is_favorite: Annotated[bool | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Page[BookmarkRead]:
    if collection_id is not None:
        await owned_collection(session, user, collection_id)
    stmt = select(Bookmark).where(Bookmark.user_id == user.id)
    predicate = cursor_predicate(Bookmark.created_at, Bookmark.id, cursor)
    if predicate is not None:
        stmt = stmt.where(predicate)
    if collection_id is not None:
        stmt = stmt.where(Bookmark.collection_id == collection_id)
    if is_favorite is not None:
        stmt = stmt.where(Bookmark.is_favorite == is_favorite)
    if tag is not None and tag.strip():
        tag_name = parse_tag_filter(tag)
        stmt = stmt.where(
            Bookmark.id.in_(
                select(bookmark_tags.c.bookmark_id)
                .join(Tag, Tag.id == bookmark_tags.c.tag_id)
                .where(Tag.user_id == user.id, Tag.name == tag_name)
            )
        )
    if q and q.strip():
        pattern = like_pattern(q.strip())
        stmt = stmt.where(
            func.coalesce(Bookmark.title, "").ilike(pattern, escape="\\")
            | func.coalesce(Bookmark.url, "").ilike(pattern, escape="\\")
            | func.coalesce(Bookmark.description, "").ilike(pattern, escape="\\")
            | func.coalesce(Bookmark.notes, "").ilike(pattern, escape="\\")
        )
    stmt = stmt.order_by(Bookmark.created_at.desc(), Bookmark.id.desc()).limit(limit + 1)
    rows = list((await session.scalars(stmt)).all())
    page, next_cursor, has_more = slice_page(rows, limit)
    return Page(
        items=[to_bookmark_read(row) for row in page], next_cursor=next_cursor, has_more=has_more
    )


@router.get("/{bookmark_id}")
async def get_bookmark(
    bookmark_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> BookmarkRead:
    return to_bookmark_read(await owned_bookmark(session, user, bookmark_id))


@router.patch("/{bookmark_id}")
async def update_bookmark(
    bookmark_id: uuid.UUID,
    body: BookmarkUpdate,
    user: CurrentUser,
    session: SessionDep,
) -> BookmarkRead:
    row = await owned_bookmark(session, user, bookmark_id)
    data = changes(body)
    if "collection_id" in data and isinstance(data["collection_id"], uuid.UUID):
        await owned_collection(session, user, data["collection_id"])
        row.collection_id = data["collection_id"]
    if "url" in data:
        row.url = str(data["url"])
    if "title" in data and isinstance(data["title"], str):
        row.title = data["title"]
    if "description" in data:
        description = data["description"]
        row.description = description if isinstance(description, str) else None
    if "notes" in data:
        notes = data["notes"]
        row.notes = notes if isinstance(notes, str) else None
    if "is_favorite" in data and isinstance(data["is_favorite"], bool):
        row.is_favorite = data["is_favorite"]
    if "tags" in data and isinstance(data["tags"], list):
        names = [name for name in data["tags"] if isinstance(name, str)]
        row.tags = await resolve_tags(session, user, names)
    if data:
        touch(row)
    await session.commit()
    return to_bookmark_read(row)


@router.delete("/{bookmark_id}", status_code=204)
async def delete_bookmark(
    bookmark_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    row = await owned_bookmark(session, user, bookmark_id)
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)
