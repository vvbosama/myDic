from collections.abc import AsyncIterator
import os
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
if os.getenv("CLOUDFLARE_WORKER") == "1":
    engine = None
    SessionLocal = None
else:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
_cloudflare_mode = False
_cloudflare_engine = None
_cloudflare_connection_string: str | None = None


class CloudflareSession:
    """Awaitable facade over sync SQLAlchemy for the Python Workers runtime."""

    def __init__(self, session: Session):
        self._session = session

    def add(self, instance: Any) -> None:
        self._session.add(instance)

    def delete(self, instance: Any) -> None:
        self._session.delete(instance)

    async def get(self, *args: Any, **kwargs: Any) -> Any:
        return self._session.get(*args, **kwargs)

    async def scalar(self, statement: Any) -> Any:
        return self._session.scalar(statement)

    async def scalars(self, statement: Any) -> Any:
        return self._session.scalars(statement)

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        return self._session.execute(statement, *args, **kwargs)

    async def flush(self) -> None:
        self._session.flush()

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()

    async def refresh(self, instance: Any) -> None:
        self._session.refresh(instance)

    def close(self) -> None:
        self._session.close()


def configure_cloudflare_database(connection_string: str) -> None:
    global SessionLocal, _cloudflare_engine, _cloudflare_mode, _cloudflare_connection_string
    if _cloudflare_mode and _cloudflare_connection_string == connection_string:
        return
    normalized = connection_string.replace("postgres://", "postgresql+pg8000://", 1)
    _cloudflare_engine = create_engine(normalized, pool_pre_ping=True)
    SessionLocal = sessionmaker(_cloudflare_engine, class_=Session, expire_on_commit=False)
    _cloudflare_mode = True
    _cloudflare_connection_string = connection_string


async def get_session() -> AsyncIterator[AsyncSession]:
    if _cloudflare_mode:
        session = SessionLocal()
        try:
            yield CloudflareSession(session)  # type: ignore[misc]
        finally:
            session.close()
        return
    async with SessionLocal() as session:
        yield session

