"""Public, read-only view of the sample library.

These endpoints are the only /demo routes and they only read. They serve the
showcase account and never the rows of anyone who registered. Everything that
writes stays under /v1, behind authentication.
"""

import asyncio
import uuid
from collections import Counter
from collections.abc import Sequence
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from app.api.bookmarks import to_bookmark_read
from app.api.collections import to_collection_read
from app.api.common import parse_tag_filter
from app.errors import not_found
from app.logging import sanitize_log_message
from app.models import Bookmark, Collection, User
from app.pagination import decode_cursor, slice_page
from app.sample_data import SAMPLE_BOOKMARKS, SAMPLE_COLLECTIONS, SHOWCASE_EMAIL
from app.schemas import BookmarkRead, CollectionRead, Page

router = APIRouter(prefix="/demo", tags=["Demo"])

SOURCE_HEADER = "X-Demo-Source"
# Below this many rows the built-in samples are added, so the demo is never bare.
MIN_BOOKMARKS = 8
MAX_ROWS = 100
DATABASE_TIMEOUT_SECONDS = 3


class Library:
    def __init__(
        self,
        source: str,
        collections: Sequence[CollectionRead],
        bookmarks: Sequence[BookmarkRead],
    ) -> None:
        counts = Counter(row.collection_id for row in bookmarks)
        self.source = source
        self.collections = _newest_first(
            [
                row.model_copy(update={"bookmark_count": counts.get(row.id, 0)})
                for row in collections
            ]
        )
        self.bookmarks = _newest_first(bookmarks)


async def load_library(request: Request, response: Response) -> Library:
    try:
        async with asyncio.timeout(DATABASE_TIMEOUT_SECONDS):
            collections, bookmarks = await _stored_rows(request)
    except Exception as exc:
        # The page still works before the first migration and while Postgres is down.
        structlog.get_logger("app.demo").warning(
            "demo_database_unavailable",
            error_type=type(exc).__name__,
            error=sanitize_log_message(str(exc)),
        )
        collections, bookmarks = [], []

    source = "postgres"
    if len(bookmarks) < MIN_BOOKMARKS:
        source = "postgres+sample" if bookmarks else "sample"
        collections = _merge(collections, _SAMPLE_COLLECTIONS)
        bookmarks = _merge(bookmarks, _SAMPLE_BOOKMARKS)
    response.headers[SOURCE_HEADER] = source
    return Library(source, collections, bookmarks)


LibraryDep = Annotated[Library, Depends(load_library)]


@router.get("/collections")
async def list_demo_collections(library: LibraryDep) -> Page[CollectionRead]:
    """Sample collections. No authentication."""
    return Page(items=library.collections, next_cursor=None, has_more=False)


@router.get("/bookmarks")
async def list_demo_bookmarks(
    library: LibraryDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    collection_id: Annotated[uuid.UUID | None, Query()] = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
    is_favorite: Annotated[bool | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Page[BookmarkRead]:
    """Sample bookmarks, with the filters and pagination of /v1/bookmarks. No authentication."""
    rows = library.bookmarks
    if collection_id is not None:
        if all(row.id != collection_id for row in library.collections):
            raise not_found("Collection was not found.")
        rows = [row for row in rows if row.collection_id == collection_id]
    if is_favorite is not None:
        rows = [row for row in rows if row.is_favorite == is_favorite]
    if tag is not None and tag.strip():
        name = parse_tag_filter(tag)
        rows = [row for row in rows if name in row.tags]
    if q and q.strip():
        needle = q.strip().lower()
        rows = [row for row in rows if _matches(row, needle)]
    if cursor:
        position = decode_cursor(cursor)
        rows = [row for row in rows if (row.created_at, row.id) < position]
    page, next_cursor, has_more = slice_page(rows, limit)
    return Page(items=page, next_cursor=next_cursor, has_more=has_more)


@router.get("/bookmarks/{bookmark_id}")
async def get_demo_bookmark(bookmark_id: uuid.UUID, library: LibraryDep) -> BookmarkRead:
    """One sample bookmark. No authentication."""
    for row in library.bookmarks:
        if row.id == bookmark_id:
            return row
    raise not_found("Bookmark was not found.")


async def _stored_rows(request: Request) -> tuple[list[CollectionRead], list[BookmarkRead]]:
    async with request.app.state.session_factory() as session:
        owner_id = await session.scalar(select(User.id).where(User.email == SHOWCASE_EMAIL))
        if owner_id is None:
            return [], []
        collections = await session.scalars(
            select(Collection)
            .where(Collection.user_id == owner_id)
            .order_by(Collection.created_at.desc(), Collection.id.desc())
            .limit(MAX_ROWS)
        )
        bookmarks = await session.scalars(
            select(Bookmark)
            .where(Bookmark.user_id == owner_id)
            .order_by(Bookmark.created_at.desc(), Bookmark.id.desc())
            .limit(MAX_ROWS)
        )
        return (
            [to_collection_read(row, 0) for row in collections],
            [to_bookmark_read(row) for row in bookmarks],
        )


def _merge[T: (CollectionRead, BookmarkRead)](stored: list[T], samples: list[T]) -> list[T]:
    known = {row.id for row in stored}
    return stored + [row for row in samples if row.id not in known]


def _newest_first[T: (CollectionRead, BookmarkRead)](rows: Sequence[T]) -> list[T]:
    return sorted(rows, key=lambda row: (row.created_at, row.id), reverse=True)


def _matches(row: BookmarkRead, needle: str) -> bool:
    fields = (row.title, row.url, row.description, row.notes)
    return any(needle in field.lower() for field in fields if field)


_SAMPLE_COLLECTIONS = [
    CollectionRead(
        id=row.id,
        name=row.name,
        description=row.description,
        bookmark_count=0,
        created_at=row.created_at,
        updated_at=row.created_at,
    )
    for row in SAMPLE_COLLECTIONS
]
_SAMPLE_BOOKMARKS = [
    BookmarkRead(
        id=row.id,
        url=row.url,
        title=row.title,
        description=row.description,
        notes=row.notes,
        collection_id=row.collection_id,
        tags=sorted(row.tags),
        is_favorite=row.is_favorite,
        created_at=row.created_at,
        updated_at=row.created_at,
    )
    for row in SAMPLE_BOOKMARKS
]
