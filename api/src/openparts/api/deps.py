"""Dépendances FastAPI : ressources partagées de l'application."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request

if TYPE_CHECKING:
    import dramatiq
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from openparts.api.ratelimit import Network, RateLimiter
    from openparts.config import Settings
    from openparts.health import HealthCheck
    from openparts.search import SearchIndex
    from openparts.storage import Storage


@dataclass
class Resources:
    """Ressources ouvertes au démarrage de l'application."""

    settings: Settings
    sessionmaker: async_sessionmaker[AsyncSession] | None = None
    broker: dramatiq.Broker | None = None
    storage: Storage | None = None
    search: SearchIndex | None = None
    forge_http: httpx.AsyncClient | None = None
    """Client HTTP des échanges OAuth avec les forges configurées."""
    rate_limiter: RateLimiter | None = None
    """Limite de débit (None : désactivée)."""
    trusted_proxies: tuple[Network, ...] = ()
    health_checks: Mapping[str, HealthCheck] = field(default_factory=dict)


def get_resources(request: Request) -> Resources:
    """Ressources de l'application en cours."""
    resources: Resources = request.app.state.resources
    return resources


ResourcesDep = Annotated["Resources", Depends(get_resources)]


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Session de base de données, fermée à la fin de la requête."""
    resources = get_resources(request)
    if resources.sessionmaker is None:  # pragma: no cover - erreur de configuration
        raise RuntimeError("base de données non configurée")
    async with resources.sessionmaker() as session:
        yield session


SessionDep = Annotated["AsyncSession", Depends(get_session)]
