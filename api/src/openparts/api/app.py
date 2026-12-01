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
from openparts.api.messages import ErrorLanguageMiddleware
from openparts.api.ratelimit import RateLimiter, RateLimitMiddleware, parse_networks, rules_from
from openparts.api.routes import (
    auth,
    catalog,
    files,
    hooks,
    jobs,
    manage,
    pieces,
    search,
    seo,
    variants,
)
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
from openparts.search import SearchError, SearchIndex
from openparts.storage import ObjectStorage

logger = logging.getLogger(__name__)

DESCRIPTION = """\
API d'OpenParts, catalogue open source de pièces imprimables en 3D.

Les pièces sont du code OpenSCAD versionné dans des dépôts git publics.
La plateforme les indexe, les compile, les valide et expose les fichiers
produits (STL, 3MF), qui ne sont qu'un cache régénérable.

- **Consulter** : `GET /pieces` (liste), `GET /pieces/{id}` (fiche),
  `GET /search` (recherche et filtres), `GET /files/{id}` (téléchargement).
- **Ajouter une pièce** : `POST /pieces` avec l'URL du dépôt, puis suivez le
  job renvoyé avec `GET /jobs/{id}`.

Les erreurs ont la forme `{"detail": "message lisible"}`, en français, ou en
anglais si l'en-tête `Accept-Language` préfère l'anglais. Les
erreurs de validation des paramètres (422) suivent le format standard de
FastAPI, avec une liste dans `detail`.
"""

TAGS = [
    {"name": "catalogue", "description": "Liste des pièces, fiches et versions."},
    {"name": "recherche", "description": "Recherche plein texte et filtres (Meilisearch)."},
    {
        "name": "variantes",
        "description": "Personnalisateur : une version construite avec d'autres valeurs.",
    },
    {
        "name": "fichiers",
        "description": "Téléchargement des fichiers produits (STL, 3MF, PNG) et des sources.",
    },
    {
        "name": "pièces",
        "description": "Ajout d'une pièce depuis un dépôt git et suivi de ses jobs.",
    },
    {
        "name": "webhooks",
        "description": "Signal des forges : un nouveau tag est indexé sans attendre.",
    },
    {
        "name": "jobs",
        "description": "Statut, journal et résultat des jobs (indexation, build, validation).",
    },
    {
        "name": "comptes",
        "description": (
            "Connexion par une forge (OAuth2), et gestion d'une pièce par les comptes "
            "qui administrent son dépôt."
        ),
    },
    {"name": "santé", "description": "État de l'API et de ses dépendances."},
]


@asynccontextmanager
async def open_resources(settings: Settings) -> AsyncIterator[Resources]:
    """Ouvre les connexions (base, Valkey, Meilisearch, S3, file) et les referme à la fin."""
    async with AsyncExitStack() as stack:
        engine = create_engine(settings)
        stack.push_async_callback(engine.dispose)
        valkey = Redis.from_url(
            str(settings.valkey_url),
            socket_connect_timeout=settings.health_timeout_s,
            socket_timeout=settings.health_timeout_s,
        )
        stack.push_async_callback(valkey.aclose)
        meili = await stack.enter_async_context(
            httpx.AsyncClient(
                base_url=str(settings.meili_url),
                headers={"Authorization": f"Bearer {settings.meili_master_key.get_secret_value()}"},
                timeout=settings.health_timeout_s,
            )
        )
        forge_http = await stack.enter_async_context(
            httpx.AsyncClient(timeout=settings.oauth_timeout_s, follow_redirects=False)
        )
        storage = ObjectStorage.from_settings(settings)
        stack.callback(storage.close)
        broker = create_broker(settings)
        stack.callback(broker.close)
        search_index = SearchIndex.from_settings(settings, timeout_s=settings.health_timeout_s * 2)
        stack.push_async_callback(search_index.aclose)
        try:
            await search_index.ensure_settings()
        except SearchError:
            logger.warning(
                "réglages de l'index de recherche non appliqués (Meilisearch indisponible)"
            )

        yield Resources(
            settings=settings,
            sessionmaker=create_sessionmaker(engine),
            broker=broker,
            storage=storage,
            search=search_index,
            forge_http=forge_http,
            rate_limiter=(
                RateLimiter(valkey, rules_from(settings)) if settings.rate_limit_enabled else None
            ),
            trusted_proxies=parse_networks(settings.trusted_proxies),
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
        openapi_tags=TAGS,
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    app.add_middleware(RateLimitMiddleware)
    # Ajouté en dernier, donc le plus à l'extérieur : traduit aussi les refus de la limite.
    app.add_middleware(ErrorLanguageMiddleware)
    app.include_router(manage.router)  # avant le catalogue : chemins plus précis
    app.include_router(variants.router)
    app.include_router(catalog.router)
    app.include_router(search.router)
    app.include_router(files.router)
    app.include_router(pieces.router)
    app.include_router(hooks.router)
    app.include_router(auth.router)
    app.include_router(jobs.router)
    app.include_router(health.router)
    app.include_router(seo.router)
    return app
