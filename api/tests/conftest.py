"""Fixtures communes : base PostgreSQL de test.

La base vient de ``OPENPARTS_TEST_DATABASE_URL`` (CI, base locale) ou, à défaut,
d'un conteneur PostgreSQL jetable lancé par testcontainers. Chaque session de
tests crée sa propre base, y applique les migrations Alembic, puis la supprime.
Chaque test s'exécute dans une transaction annulée à la fin.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, make_url, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, create_async_engine

API_DIR = Path(__file__).resolve().parents[1]
POSTGRES_IMAGE = "postgres:18"


def alembic_config() -> Config:
    """Configuration Alembic du projet, sans reconfigurer la journalisation de pytest."""
    config = Config(str(API_DIR / "alembic.ini"))
    config.attributes["configure_logger"] = False
    return config


def run_alembic(connection: Connection, action: str, revision: str) -> None:
    """Exécute ``alembic upgrade|downgrade <revision>`` sur une connexion existante."""
    config = alembic_config()
    config.attributes["connection"] = connection
    getattr(command, action)(config, revision)


@pytest.fixture(scope="session")
def postgres_server_url() -> Iterator[str]:
    """URL (asyncpg) d'un serveur PostgreSQL utilisable pour les tests."""
    configured = os.environ.get("OPENPARTS_TEST_DATABASE_URL")
    if configured:
        yield configured
        return
    try:
        from testcontainers.community.postgres import PostgresContainer  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        pytest.skip("testcontainers absent et OPENPARTS_TEST_DATABASE_URL non définie")
    container = PostgresContainer(POSTGRES_IMAGE, driver="asyncpg")
    try:
        container.start()
    except Exception as exc:  # noqa: BLE001  # pragma: no cover - dépend de l'environnement
        pytest.skip(
            f"PostgreSQL indisponible (Docker requis ou OPENPARTS_TEST_DATABASE_URL) : {exc}"
        )
    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest.fixture(scope="session")
async def database_url(postgres_server_url: str) -> AsyncIterator[str]:
    """Crée une base vide propre à cette session de tests, puis la supprime."""
    server = make_url(postgres_server_url)
    name = f"openparts_test_{uuid.uuid4().hex[:12]}"
    admin = create_async_engine(server.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield server.set(database=name).render_as_string(hide_password=False)
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


@pytest.fixture(scope="session")
async def migrated_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    """Moteur sur une base migrée jusqu'à la dernière révision."""
    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        await conn.run_sync(run_alembic, "upgrade", "head")
    yield engine
    await engine.dispose()


@pytest.fixture
async def connection(migrated_engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """Connexion dans une transaction annulée à la fin du test."""
    async with migrated_engine.connect() as conn:
        transaction = await conn.begin()
        try:
            yield conn
        finally:
            await transaction.rollback()


@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """Session ORM : ses commits deviennent des points de sauvegarde, tout est annulé ensuite."""
    async with AsyncSession(
        bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    ) as db:
        yield db


# --------------------------------------------------------------------------- Meilisearch

MEILI_IMAGE = "getmeili/meilisearch:v1.57"
MEILI_TEST_KEY = "cle-maitre-de-test-0123456789"


@pytest.fixture(scope="session")
def meili_server() -> Iterator[tuple[str, str]]:
    """(URL, clé maître) d'un Meilisearch de test."""
    configured = os.environ.get("OPENPARTS_TEST_MEILI_URL")
    if configured:
        yield configured, os.environ.get("OPENPARTS_TEST_MEILI_KEY", MEILI_TEST_KEY)
        return
    try:
        from testcontainers.core.container import DockerContainer  # noqa: PLC0415
        from testcontainers.core.wait_strategies import LogMessageWaitStrategy  # noqa: PLC0415
    except ImportError:  # pragma: no cover
        pytest.skip("testcontainers absent et OPENPARTS_TEST_MEILI_URL non définie")
    container = (
        DockerContainer(MEILI_IMAGE)
        .with_env("MEILI_MASTER_KEY", MEILI_TEST_KEY)
        .with_env("MEILI_NO_ANALYTICS", "true")
        .with_exposed_ports(7700)
        .waiting_for(LogMessageWaitStrategy("Actix runtime found").with_startup_timeout(60))
    )
    try:
        container.start()
    except Exception as exc:  # noqa: BLE001  # pragma: no cover - dépend de l'environnement
        pytest.skip(f"Meilisearch indisponible (Docker requis ou OPENPARTS_TEST_MEILI_URL) : {exc}")
    try:
        host = container.get_container_host_ip()
        yield f"http://{host}:{container.get_exposed_port(7700)}", MEILI_TEST_KEY
    finally:
        container.stop()
