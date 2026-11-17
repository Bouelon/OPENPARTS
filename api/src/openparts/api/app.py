"""Fabrique de l'application FastAPI.

Lancement : ``uvicorn openparts.api.app:create_app --factory``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from openparts import __version__
from openparts.api import health
from openparts.config import Settings, get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.health import (
    HealthCheck,
    database_check,
    meilisearch_check,
    storage_check,
    valkey_check,
    worker_check,
)
from openparts.storage import create_s3_client

DESCRIPTION = """\
API d'OpenParts, catalogue open source de pièces imprimables en 3D.

Les pièces sont du code OpenSCAD versionné dans des dépôts git publics.
La plateforme les indexe, les compile, les valide et expose les fichiers
produits (STL, 3MF), qui ne sont qu'un cache régénérable.
"""


def create_app(
    settings: Settings | None = None,
    *,
    health_checks: Mapping[str, HealthCheck] | None = None,
) -> FastAPI:
    """Construit l'application.

    ``health_checks`` remplace les vérifications réelles (tests) ; dans ce cas,
    aucune connexion aux dépendances n'est ouverte.
    """
    config = settings or get_settings()
    logging.basicConfig(level=config.log_level, format="%(levelname)s %(name)s : %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.health_timeout_s = config.health_timeout_s
        if health_checks is not None:
            app.state.health_checks = dict(health_checks)
            yield
            return
        async with AsyncExitStack() as stack:
            engine = create_engine(config)
            stack.push_async_callback(engine.dispose)
            valkey = Redis.from_url(
                str(config.valkey_url), socket_connect_timeout=config.health_timeout_s
            )
            stack.push_async_callback(valkey.aclose)
            meili = await stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=str(config.meili_url),
                    headers={
                        "Authorization": f"Bearer {config.meili_master_key.get_secret_value()}"
                    },
                    timeout=config.health_timeout_s,
                )
            )
            s3 = create_s3_client(config)
            stack.callback(s3.close)

            app.state.engine = engine
            app.state.sessionmaker = create_sessionmaker(engine)
            app.state.health_checks = {
                "database": database_check(engine),
                "valkey": valkey_check(valkey),
                "meilisearch": meilisearch_check(meili),
                "storage": storage_check(s3, config.s3_bucket),
                "worker": worker_check(valkey),
            }
            yield

    app = FastAPI(
        title="OpenParts",
        version=__version__,
        description=DESCRIPTION,
        license_info={"name": "AGPL-3.0-only", "identifier": "AGPL-3.0-only"},
        lifespan=lifespan,
    )
    app.include_router(health.router)
    return app
