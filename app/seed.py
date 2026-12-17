import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.pool import NullPool

from app.config import load_settings
from app.database import create_db_engine
from app.models import Bookmark, Collection, Note, Tag, User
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
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
