"""Vérifications de santé des dépendances (base, Valkey, Meilisearch, stockage objet).

Chaque vérification est une coroutine sans argument qui lève une exception si
la dépendance ne répond pas correctement. :func:`run_checks` les exécute en
parallèle, chacune avec un délai maximal.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from sqlalchemy import text

if TYPE_CHECKING:
    import httpx
    from mypy_boto3_s3 import S3Client
    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

HealthCheck = Callable[[], Awaitable[None]]

#: Préfixe des clés Valkey de battement de cœur des workers (``<préfixe><hôte>:<pid>``).
WORKER_HEARTBEAT_PREFIX = "openparts:worker:"
Status = Literal["ok", "error"]


class DependencyError(RuntimeError):
    """Une dépendance a répondu, mais pas comme attendu."""


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Résultat d'une vérification."""

    status: Status
    latency_ms: float
    error: str | None = None


def database_check(engine: AsyncEngine) -> HealthCheck:
    """PostgreSQL répond et le schéma est migré."""

    async def check() -> None:
        async with engine.connect() as conn:
            version = await conn.scalar(text("SELECT version_num FROM alembic_version"))
        if not version:
            raise DependencyError("schéma non migré")

    return check


def valkey_check(client: Redis) -> HealthCheck:
    """Valkey répond à PING."""

    async def check() -> None:
        if not await client.ping():
            raise DependencyError("PING sans réponse")

    return check


def worker_check(client: Redis) -> HealthCheck:
    """Au moins un worker Dramatiq a signalé sa présence récemment."""

    async def check() -> None:
        async for _ in client.scan_iter(match=f"{WORKER_HEARTBEAT_PREFIX}*", count=100):
            return
        raise DependencyError("aucun worker actif")

    return check


def meilisearch_check(client: httpx.AsyncClient) -> HealthCheck:
    """Meilisearch est disponible et accepte la clé configurée."""

    async def check() -> None:
        response = await client.get("/version")
        if response.status_code != 200:
            raise DependencyError(f"HTTP {response.status_code}")

    return check


def storage_check(client: S3Client, bucket: str) -> HealthCheck:
    """Le bucket existe et la clé y a accès."""

    async def check() -> None:
        await asyncio.to_thread(client.head_bucket, Bucket=bucket)

    return check


async def _timed(check: HealthCheck, limit_s: float) -> CheckResult:
    start = time.perf_counter()
    try:
        async with asyncio.timeout(limit_s):
            await check()
    except Exception as exc:  # noqa: BLE001 - toute panne doit être rapportée, pas propagée
        latency = (time.perf_counter() - start) * 1000
        logger.warning("vérification de santé en échec : %r", exc)
        # On n'expose que le type d'erreur : le message peut révéler des adresses internes.
        name = "Timeout" if isinstance(exc, TimeoutError) else type(exc).__name__
        return CheckResult("error", round(latency, 1), name)
    return CheckResult("ok", round((time.perf_counter() - start) * 1000, 1))


async def run_checks(checks: Mapping[str, HealthCheck], limit_s: float) -> dict[str, CheckResult]:
    """Exécute toutes les vérifications en parallèle, chacune limitée à ``limit_s`` secondes."""
    names = list(checks)
    results = await asyncio.gather(*(_timed(checks[name], limit_s) for name in names))
    return dict(zip(names, results, strict=True))
