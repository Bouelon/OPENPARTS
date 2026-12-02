"""Les migrations Alembic s'appliquent, s'annulent et correspondent aux modèles."""

from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect
from sqlalchemy.ext.asyncio import create_async_engine

from openparts.db import Base
from tests.conftest import alembic_config, run_alembic

pytestmark = pytest.mark.db

TABLES = {
    "pieces",
    "click_counts",
    "search_counts",
    "versions",
    "build_jobs",
    "artifacts",
    "accounts",
    "sessions",
    "piece_claims",
}


def _tables(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names()) - {"alembic_version"}


def _diff(connection: Connection) -> list[object]:
    context = MigrationContext.configure(
        connection, opts={"compare_type": True, "compare_server_default": True}
    )
    return list(compare_metadata(context, Base.metadata))


def test_une_seule_tete_de_migration() -> None:
    assert len(ScriptDirectory.from_config(alembic_config()).get_heads()) == 1


async def test_montee_descente_montee(database_url: str) -> None:
    # Base dédiée : ce test ne doit pas toucher la base partagée des autres tests.
    engine = create_async_engine(database_url.replace("openparts_test_", "openparts_mig_"))
    admin = create_async_engine(database_url, isolation_level="AUTOCOMMIT")
    name = engine.url.database
    async with admin.connect() as conn:
        await conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    try:
        async with engine.begin() as conn:
            await conn.run_sync(run_alembic, "upgrade", "head")
            assert await conn.run_sync(_tables) == TABLES
            assert await conn.run_sync(_diff) == [], "les modèles et les migrations divergent"

            await conn.run_sync(run_alembic, "downgrade", "base")
            assert await conn.run_sync(_tables) == set()

            await conn.run_sync(run_alembic, "upgrade", "head")
            assert await conn.run_sync(_tables) == TABLES
    finally:
        await engine.dispose()
        async with admin.connect() as conn:
            await conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await admin.dispose()
