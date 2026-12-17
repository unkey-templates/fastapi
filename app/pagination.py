import base64
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import ColumnElement, and_, or_
from sqlalchemy.orm import InstrumentedAttribute

from app.errors import bad_request


class HasCursor(Protocol):
    created_at: datetime
    id: uuid.UUID


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    stamp = _as_utc(created_at).isoformat()
    raw = f"{stamp}|{row_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    if not cursor or len(cursor) > 512 or cursor != cursor.strip():
        raise bad_request("The cursor is invalid.")
    padded = cursor + ("=" * (-len(cursor) % 4))
    try:
        decoded = base64.urlsafe_b64decode(padded.encode()).decode()
        stamp, raw_id = decoded.split("|", 1)
        created_at = datetime.fromisoformat(stamp)
        row_id = uuid.UUID(raw_id)
    except (ValueError, UnicodeDecodeError) as exc:
        raise bad_request("The cursor is invalid.") from exc
    if created_at.tzinfo is None:
        raise bad_request("The cursor is invalid.")
    return _as_utc(created_at), row_id


def cursor_predicate(
    created_at_column: InstrumentedAttribute[datetime],
    id_column: InstrumentedAttribute[uuid.UUID],
    cursor: str | None,
) -> ColumnElement[bool] | None:
    if cursor is None or cursor == "":
        return None
    created_at, row_id = decode_cursor(cursor)
    return or_(
        created_at_column < created_at,
        and_(created_at_column == created_at, id_column < row_id),
    )


def slice_page[T: HasCursor](rows: Sequence[T], limit: int) -> tuple[list[T], str | None, bool]:
    has_more = len(rows) > limit
    page = list(rows[:limit])
    if not page or not has_more:
        return page, None, False
    last = page[-1]
    return page, encode_cursor(last.created_at, last.id), True


def like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
