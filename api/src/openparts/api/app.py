"""Fabrique de l'application FastAPI.

Lancement : ``uvicorn openparts.api.app:create_app --factory``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from openparts import __version__
from openparts.api import health
from openparts.api.deps import Resources
from openparts.api.routes import jobs, pieces
from openparts.config import Settings, get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.health import (
    database_check,
    meilisearch_check,
    storage_check,
    valkey_check,
    worker_check,
)
from openparts.queue import create_broker
from openparts.storage import ObjectStorage

DESCRIPTION = """\
API d'OpenParts, catalogue open source de pièces imprimables en 3D.

Les pièces sont du code OpenSCAD versionné dans des dépôts git publics.
La plateforme les indexe, les compile, les valide et expose les fichiers
produits (STL, 3MF), qui ne sont qu'un cache régénérable.

Pour ajouter une pièce : `POST /pieces` avec l'URL du dépôt, puis suivez le
job renvoyé avec `GET /jobs/{id}`.
"""


@asynccontextmanager
async def open_resources(settings: Settings) -> AsyncIterator[Resources]:
    """Ouvre les connexions (base, Valkey, Meilisearch, S3, file) et les referme à la fin."""
    async with AsyncExitStack() as stack:
        engine = create_engine(settings)
        stack.push_async_callback(engine.dispose)
        valkey = Redis.from_url(
            str(settings.valkey_url), socket_connect_timeout=settings.health_timeout_s
        )
        stack.push_async_callback(valkey.aclose)
        meili = await stack.enter_async_context(
            httpx.AsyncClient(
                base_url=str(settings.meili_url),
                headers={"Authorization": f"Bearer {settings.meili_master_key.get_secret_value()}"},
                timeout=settings.health_timeout_s,
            )
        )
        storage = ObjectStorage.from_settings(settings)
        stack.callback(storage.close)
        broker = create_broker(settings)
        stack.callback(broker.close)

        yield Resources(
            settings=settings,
            sessionmaker=create_sessionmaker(engine),
            broker=broker,
            storage=storage,
            health_checks={
                "database": database_check(engine),
                "valkey": valkey_check(valkey),
                "meilisearch": meilisearch_check(meili),
                "storage": storage_check(storage.client, settings.s3_bucket),
                "worker": worker_check(valkey),
            },
        )


def create_app(settings: Settings | None = None, *, resources: Resources | None = None) -> FastAPI:
    """Construit l'application.

    ``resources`` remplace les ressources réelles (tests) : aucune connexion
    n'est alors ouverte au démarrage.
    """
    config = settings or (resources.settings if resources else get_settings())
    logging.basicConfig(level=config.log_level, format="%(levelname)s %(name)s : %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if resources is not None:
            app.state.resources = resources
            yield
            return
        async with open_resources(config) as opened:
            app.state.resources = opened
            yield

    app = FastAPI(
        title="OpenParts",
        version=__version__,
        description=DESCRIPTION,
        license_info={"name": "AGPL-3.0-only", "identifier": "AGPL-3.0-only"},
        lifespan=lifespan,
    )
    app.include_router(health.router)
    app.include_router(pieces.router)
    app.include_router(jobs.router)
    return app
