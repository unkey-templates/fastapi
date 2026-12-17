from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from app.api.common import owned_bookmark, owned_note, touch
from app.deps import CurrentUser, SessionDep
from app.models import Note
from app.pagination import cursor_predicate, slice_page
from app.schemas import NoteCreate, NoteRead, NoteUpdate, Page

router = APIRouter(tags=["Notes"])


@router.post("/v1/bookmarks/{bookmark_id}/notes", status_code=201)
async def create_note(
    bookmark_id: UUID, body: NoteCreate, user: CurrentUser, session: SessionDep
) -> NoteRead:
    bookmark = await owned_bookmark(session, user, bookmark_id)
    row = Note(user_id=user.id, bookmark_id=bookmark.id, body=body.body)
    session.add(row)
    await session.commit()
    return NoteRead.model_validate(row)


@router.get("/v1/bookmarks/{bookmark_id}/notes")
async def list_notes(
    bookmark_id: UUID,
    user: CurrentUser,
    session: SessionDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[NoteRead]:
    bookmark = await owned_bookmark(session, user, bookmark_id)
    stmt = select(Note).where(Note.bookmark_id == bookmark.id, Note.user_id == user.id)
    predicate = cursor_predicate(Note.created_at, Note.id, cursor)
    if predicate is not None:
        stmt = stmt.where(predicate)
    stmt = stmt.order_by(Note.created_at.desc(), Note.id.desc()).limit(limit + 1)
    rows = list((await session.scalars(stmt)).all())
    page, next_cursor, has_more = slice_page(rows, limit)
    return Page(
        items=[NoteRead.model_validate(row) for row in page],
        next_cursor=next_cursor,
        has_more=has_more,
    )


@router.get("/v1/notes/{note_id}")
async def get_note(note_id: UUID, user: CurrentUser, session: SessionDep) -> NoteRead:
    return NoteRead.model_validate(await owned_note(session, user, note_id))


@router.patch("/v1/notes/{note_id}")
async def update_note(
    note_id: UUID, body: NoteUpdate, user: CurrentUser, session: SessionDep
) -> NoteRead:
    row = await owned_note(session, user, note_id)
    row.body = body.body
    touch(row)
    await session.commit()
    return NoteRead.model_validate(row)


@router.delete("/v1/notes/{note_id}", status_code=204)
async def delete_note(note_id: UUID, user: CurrentUser, session: SessionDep) -> Response:
    row = await owned_note(session, user, note_id)
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)
