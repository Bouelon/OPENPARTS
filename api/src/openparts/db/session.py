"""Moteur et sessions SQLAlchemy asynchrones."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

if TYPE_CHECKING:
    from openparts.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    """Moteur asynchrone (asyncpg) configuré depuis les paramètres."""
    return create_async_engine(
        str(settings.database_url),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Fabrique de sessions ; les objets restent lisibles après commit."""
    return async_sessionmaker(engine, expire_on_commit=False)
