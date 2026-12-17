from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.api.common import ensure_tag_name, owned_tag, touch
from app.deps import CurrentUser, SessionDep
from app.models import Tag
from app.pagination import cursor_predicate, like_pattern, slice_page
from app.schemas import Page, TagCreate, TagRead, TagUpdate

router = APIRouter(prefix="/v1/tags", tags=["Tags"])


@router.post("", status_code=201)
async def create_tag(body: TagCreate, user: CurrentUser, session: SessionDep) -> TagRead:
    await ensure_tag_name(session, user, body.name)
    row = Tag(user_id=user.id, name=body.name)
    session.add(row)
    await session.commit()
    return TagRead.model_validate(row)


@router.get("")
async def list_tags(
    user: CurrentUser,
    session: SessionDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Page[TagRead]:
    stmt = select(Tag).where(Tag.user_id == user.id)
    predicate = cursor_predicate(Tag.created_at, Tag.id, cursor)
    if predicate is not None:
        stmt = stmt.where(predicate)
    if q and q.strip():
        stmt = stmt.where(Tag.name.ilike(like_pattern(q.strip()), escape="\\"))
    stmt = stmt.order_by(Tag.created_at.desc(), Tag.id.desc()).limit(limit + 1)
    rows = list((await session.scalars(stmt)).all())
    page, next_cursor, has_more = slice_page(rows, limit)
    return Page(
        items=[TagRead.model_validate(row) for row in page],
        next_cursor=next_cursor,
        has_more=has_more,
    )


@router.get("/{tag_id}")
async def get_tag(tag_id: UUID, user: CurrentUser, session: SessionDep) -> TagRead:
    return TagRead.model_validate(await owned_tag(session, user, tag_id))


@router.patch("/{tag_id}")
async def update_tag(
    tag_id: UUID, body: TagUpdate, user: CurrentUser, session: SessionDep
) -> TagRead:
    row = await owned_tag(session, user, tag_id)
    await ensure_tag_name(session, user, body.name, ignore_id=row.id)
    row.name = body.name
    touch(row)
    await session.commit()
    return TagRead.model_validate(row)


@router.delete("/{tag_id}", status_code=204)
async def delete_tag(tag_id: UUID, user: CurrentUser, session: SessionDep) -> Response:
    row = await owned_tag(session, user, tag_id)
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)
