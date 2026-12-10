from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import DATABASE_URL


def normalize_db_url(url: str) -> str:
    """Neon / Render bergan postgres:// manzilini async psycopg drayveriga moslaydi."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DB_URL = normalize_db_url(DATABASE_URL)
IS_SQLITE = DB_URL.startswith("sqlite")

engine = create_async_engine(
    DB_URL,
    pool_pre_ping=not IS_SQLITE,
    pool_recycle=300 if not IS_SQLITE else -1,
    **(
        {}
        if IS_SQLITE
        # Neon pooler (PgBouncer) bilan prepared statement muammosi bo'lmasligi uchun
        else {"pool_size": 5, "max_overflow": 5, "connect_args": {"prepare_threshold": None}}
    ),
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    from . import models  # noqa: F401  (jadvallarni ro'yxatdan o'tkazish)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
