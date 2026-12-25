import asyncio
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.config import load_settings
from app.database import create_db_engine
from app.models import Bookmark, Collection, Note, Tag, User
from app.sample_data import (
    SAMPLE_BOOKMARKS,
    SAMPLE_COLLECTIONS,
    SHOWCASE_EMAIL,
    SHOWCASE_NAME,
)
from app.security import hash_password

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "BookmarkDemo123!"
DEMO_NAME = "Demo Reader"


async def seed() -> None:
    settings = load_settings()
    engine = create_db_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            await seed_showcase(session)
            await seed_demo_user(session)
    finally:
        await engine.dispose()


async def seed_showcase(session: AsyncSession) -> None:
    """Fill the account that the public demo page reads."""
    existing = await session.scalar(select(User).where(User.email == SHOWCASE_EMAIL))
    if existing is not None:
        print("Showcase library already seeded")
        return
    # The password is thrown away. Nobody signs in as this account.
    user = User(
        email=SHOWCASE_EMAIL,
        password_hash=hash_password(secrets.token_urlsafe(48)),
        display_name=SHOWCASE_NAME,
    )
    session.add(user)
    await session.flush()
    names = sorted({name for row in SAMPLE_BOOKMARKS for name in row.tags})
    tags = {name: Tag(user_id=user.id, name=name) for name in names}
    session.add_all(tags.values())
    session.add_all(
        Collection(
            id=row.id,
            user_id=user.id,
            name=row.name,
            description=row.description,
            created_at=row.created_at,
            updated_at=row.created_at,
        )
        for row in SAMPLE_COLLECTIONS
    )
    await session.flush()
    session.add_all(
        Bookmark(
            id=row.id,
            user_id=user.id,
            collection_id=row.collection_id,
            url=row.url,
            title=row.title,
            description=row.description,
            notes=row.notes,
            is_favorite=row.is_favorite,
            tags=[tags[name] for name in row.tags],
            created_at=row.created_at,
            updated_at=row.created_at,
        )
        for row in SAMPLE_BOOKMARKS
    )
    await session.commit()
    print(f"Seeded the showcase library with {len(SAMPLE_BOOKMARKS)} bookmarks")


async def seed_demo_user(session: AsyncSession) -> None:
    """Create the account the README signs in with."""
    existing = await session.scalar(select(User).where(User.email == DEMO_EMAIL))
    if existing is not None:
        print(f"Seed already applied for {DEMO_EMAIL}")
        return
    user = User(
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASSWORD),
        display_name=DEMO_NAME,
    )
    session.add(user)
    await session.flush()
    collection = Collection(
        user_id=user.id,
        name="Reading",
        description="Links to come back to.",
    )
    python_tag = Tag(user_id=user.id, name="python")
    docs_tag = Tag(user_id=user.id, name="docs")
    session.add_all([collection, python_tag, docs_tag])
    await session.flush()
    favorite = Bookmark(
        user_id=user.id,
        collection_id=collection.id,
        url="https://fastapi.tiangolo.com/",
        title="FastAPI documentation",
        description="The FastAPI reference.",
        notes="Start with the tutorial, then the user guide.",
        is_favorite=True,
        tags=[python_tag, docs_tag],
    )
    other = Bookmark(
        user_id=user.id,
        collection_id=collection.id,
        url="https://docs.sqlalchemy.org/",
        title="SQLAlchemy documentation",
        description="ORM and core.",
        notes=None,
        is_favorite=False,
        tags=[python_tag],
    )
    session.add_all([favorite, other])
    await session.flush()
    session.add(
        Note(
            user_id=user.id,
            bookmark_id=favorite.id,
            body="The dependency injection chapter is the one to reread.",
        )
    )
    await session.commit()
    print(f"Seeded {DEMO_EMAIL}")


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
