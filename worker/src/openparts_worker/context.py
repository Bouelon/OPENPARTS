"""Ressources d'un processus worker : base, stockage, file, bac à sable.

Créées à la première utilisation, dans la boucle d'événements des acteurs
asynchrones (une par processus Dramatiq).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import dramatiq

from openparts.config import Settings, get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.search import SearchIndex
from openparts.storage import ObjectStorage, Storage
from openparts_worker.sandbox import SandboxClient

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

SANDBOX_MARGIN_S = 60


@dataclass
class WorkerContext:
    """Dépendances des tâches (substituables en test)."""

    settings: Settings
    sessionmaker: async_sessionmaker[AsyncSession]
    storage: Storage
    broker: dramatiq.Broker
    sandbox: SandboxClient | None
    search: SearchIndex | None = None


_context: WorkerContext | None = None


def get_context() -> WorkerContext:
    """Contexte du processus, créé à la première demande."""
    global _context  # noqa: PLW0603
    if _context is None:
        settings = get_settings()
        token = settings.runner_token
        _context = WorkerContext(
            settings=settings,
            sessionmaker=create_sessionmaker(create_engine(settings)),
            storage=ObjectStorage.from_settings(settings),
            broker=dramatiq.get_broker(),
            sandbox=(
                SandboxClient(
                    str(settings.runner_url),
                    token.get_secret_value(),
                    settings.build_timeout_s + SANDBOX_MARGIN_S,
                )
                if token is not None
                else None
            ),
            search=SearchIndex.from_settings(settings),
        )
    return _context


def set_context(context: WorkerContext | None) -> None:
    """Remplace le contexte (tests)."""
    global _context  # noqa: PLW0603
    _context = context
