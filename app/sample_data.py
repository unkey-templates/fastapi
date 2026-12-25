"""The sample library behind the public demo.

The seed writes these rows to Postgres under the showcase account. The /demo
endpoints fall back to them when that account is missing or nearly empty.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

# ".invalid" is a reserved domain that registration and login both reject, so
# nobody can sign in as this account and change what the public demo shows.
SHOWCASE_EMAIL = "showcase@bookmarks.invalid"
SHOWCASE_NAME = "Showcase"

_NAMESPACE = uuid.UUID("6f0b6d0e-3a53-4d0c-9a3f-0f2f5d1c7b11")


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, f"{kind}:{key}")


@dataclass(frozen=True, slots=True)
class SampleCollection:
    name: str
    description: str
    created_at: datetime

    @property
    def id(self) -> uuid.UUID:
        return _id("collection", self.name)


@dataclass(frozen=True, slots=True)
class SampleBookmark:
    collection: str
    url: str
    title: str
    description: str
    created_at: datetime
    tags: tuple[str, ...]
    notes: str | None = None
    is_favorite: bool = False

    @property
    def id(self) -> uuid.UUID:
        return _id("bookmark", self.url)

    @property
    def collection_id(self) -> uuid.UUID:
        return _id("collection", self.collection)


def _at(month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=UTC)


SAMPLE_COLLECTIONS: tuple[SampleCollection, ...] = (
    SampleCollection("API design", "Standards and guides for HTTP APIs.", _at(11, 6, 9, 0)),
    SampleCollection("Postgres", "Indexing, locking, and query plans.", _at(11, 5, 9, 0)),
    SampleCollection("Python", "The libraries this service is built on.", _at(11, 4, 9, 0)),
    SampleCollection("Frontend", "Layout, performance, and accessibility.", _at(11, 3, 9, 0)),
    SampleCollection("Long reads", "Worth an hour with a coffee.", _at(11, 2, 9, 0)),
)

SAMPLE_BOOKMARKS: tuple[SampleBookmark, ...] = (
    SampleBookmark(
        "API design",
        "https://www.rfc-editor.org/rfc/rfc9457.html",
        "RFC 9457: Problem Details for HTTP APIs",
        "The standard shape for machine-readable API errors.",
        _at(12, 18, 16, 42),
        ("errors", "http", "standards"),
        "Every error from this API uses this format. Section 3 covers the type, title, "
        "status, detail, and instance members.",
        True,
    ),
    SampleBookmark(
        "Postgres",
        "https://use-the-index-luke.com/",
        "Use The Index, Luke",
        "A guide to database indexing and SQL performance for developers.",
        _at(12, 17, 11, 5),
        ("indexing", "performance", "sql"),
        "Read the pagination chapter before adding OFFSET to anything.",
        True,
    ),
    SampleBookmark(
        "Python",
        "https://fastapi.tiangolo.com/tutorial/dependencies/",
        "Dependencies in FastAPI",
        "How to share sessions, auth, and parameters between endpoints.",
        _at(12, 16, 14, 20),
        ("fastapi", "python"),
        "The session and current user dependencies in this project follow this page.",
    ),
    SampleBookmark(
        "API design",
        "https://google.aip.dev/158",
        "AIP-158: Pagination",
        "Google's guidance on page tokens and page sizes.",
        _at(12, 15, 9, 31),
        ("http", "pagination", "standards"),
        "Page tokens should be opaque to the caller.",
    ),
    SampleBookmark(
        "Frontend",
        "https://web.dev/articles/inp",
        "Interaction to Next Paint (INP)",
        "What the metric measures and how to read a score.",
        _at(12, 14, 17, 8),
        ("performance", "web"),
        "Good is 200 milliseconds or less at the 75th percentile.",
    ),
    SampleBookmark(
        "Long reads",
        "https://boringtechnology.club/",
        "Choose Boring Technology",
        "Dan McKinley on spending your innovation tokens carefully.",
        _at(12, 13, 20, 15),
        ("architecture", "teams"),
        "Send this to the team before the next tooling debate.",
        True,
    ),
    SampleBookmark(
        "Postgres",
        "https://www.postgresql.org/docs/current/using-explain.html",
        "Using EXPLAIN",
        "How to read a query plan, node by node.",
        _at(12, 12, 10, 44),
        ("performance", "sql"),
        "Compare estimated rows with actual rows first.",
    ),
    SampleBookmark(
        "Python",
        "https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html",
        "Asynchronous I/O in SQLAlchemy",
        "AsyncEngine, AsyncSession, and avoiding implicit loads.",
        _at(12, 11, 13, 2),
        ("async", "python", "sql"),
        "Use selectin loading for relationships. Lazy loads fail under asyncio.",
    ),
    SampleBookmark(
        "API design",
        "https://docs.stripe.com/api/idempotent_requests",
        "Idempotent requests",
        "How Stripe makes retries safe with an idempotency key.",
        _at(12, 10, 15, 27),
        ("http", "reliability"),
    ),
    SampleBookmark(
        "Long reads",
        "https://sre.google/sre-book/table-of-contents/",
        "Site Reliability Engineering",
        "Google's SRE book, free to read online.",
        _at(12, 9, 19, 50),
        ("operations", "reliability"),
        "Start with the chapter on service level objectives.",
    ),
    SampleBookmark(
        "Frontend",
        "https://www.w3.org/WAI/WCAG22/quickref/",
        "How to Meet WCAG (Quick Reference)",
        "Every success criterion with techniques and failures.",
        _at(12, 8, 11, 36),
        ("accessibility", "standards", "web"),
        None,
        True,
    ),
    SampleBookmark(
        "Postgres",
        "https://wiki.postgresql.org/wiki/Don%27t_Do_This",
        "Don't Do This",
        "Common Postgres mistakes and what to do instead.",
        _at(12, 7, 9, 12),
        ("schema", "sql"),
        "Use timestamptz, not timestamp.",
    ),
    SampleBookmark(
        "Python",
        "https://docs.astral.sh/uv/",
        "uv",
        "Python package and project manager from Astral.",
        _at(12, 6, 16, 0),
        ("python", "tooling"),
        "Commit uv.lock and install with uv sync --frozen in CI.",
    ),
    SampleBookmark(
        "API design",
        "https://spec.openapis.org/oas/v3.1.0.html",
        "OpenAPI Specification 3.1.0",
        "The full text of the specification.",
        _at(12, 5, 10, 18),
        ("openapi", "standards"),
    ),
    SampleBookmark(
        "Frontend",
        "https://every-layout.dev/",
        "Every Layout",
        "Composable CSS layouts that adapt without breakpoints.",
        _at(12, 4, 14, 55),
        ("css", "web"),
        "The sidebar and switcher layouts are the most reusable.",
    ),
    SampleBookmark(
        "Long reads",
        "https://12factor.net/",
        "The Twelve-Factor App",
        "Principles for building services that deploy cleanly.",
        _at(12, 3, 18, 21),
        ("architecture", "operations"),
        "Factor three is why configuration lives in environment variables.",
    ),
    SampleBookmark(
        "Postgres",
        "https://www.pgbouncer.org/features.html",
        "PgBouncer features",
        "What works in session, transaction, and statement pooling.",
        _at(12, 2, 12, 40),
        ("pooling", "reliability"),
        "Transaction pooling is why the statement cache is off in this project.",
    ),
    SampleBookmark(
        "Python",
        "https://docs.pydantic.dev/latest/concepts/validators/",
        "Pydantic validators",
        "Field and model validators, and the order they run in.",
        _at(12, 1, 15, 9),
        ("python", "validation"),
    ),
    SampleBookmark(
        "API design",
        "https://opensource.zalando.com/restful-api-guidelines/",
        "Zalando RESTful API Guidelines",
        "A complete public style guide for HTTP APIs.",
        _at(11, 28, 9, 47),
        ("http", "standards"),
        "A good starting point when writing your own style guide.",
    ),
    SampleBookmark(
        "Python",
        "https://alembic.sqlalchemy.org/en/latest/autogenerate.html",
        "Auto Generating Migrations",
        "What Alembic detects, and what you still write by hand.",
        _at(11, 26, 13, 33),
        ("python", "schema"),
        "Renamed columns show up as a drop and an add. Always review the file.",
    ),
    SampleBookmark(
        "Postgres",
        "https://www.postgresql.org/docs/current/mvcc.html",
        "Concurrency Control",
        "Isolation levels, explicit locks, and MVCC.",
        _at(11, 24, 10, 26),
        ("locking", "sql"),
    ),
    SampleBookmark(
        "Frontend",
        "https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_grid_layout",
        "CSS grid layout",
        "Reference and guides for two-dimensional layout.",
        _at(11, 21, 16, 17),
        ("css", "web"),
    ),
    SampleBookmark(
        "Python",
        "https://docs.python.org/3/library/asyncio-task.html",
        "Coroutines and Tasks",
        "Task groups, timeouts, and cancellation in asyncio.",
        _at(11, 19, 11, 58),
        ("async", "python"),
        "asyncio.timeout keeps a slow dependency from holding a request open.",
    ),
    SampleBookmark(
        "Long reads",
        "https://infiniteundo.com/post/25326999628/falsehoods-programmers-believe-about-time",
        "Falsehoods programmers believe about time",
        "A list of assumptions that will eventually page you.",
        _at(11, 17, 20, 4),
        ("architecture", "time"),
    ),
)
