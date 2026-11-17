"""Fixtures du worker : broker en mémoire, Valkey simulé, serveur git, base de test."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import dramatiq
import fakeredis
import pytest
from dramatiq.brokers.stub import StubBroker
from dramatiq.middleware import AsyncIO

from openparts.config import get_settings
from openparts.queue import Queue

# Le broker doit exister avant l'import des acteurs.
stub_broker = StubBroker()
stub_broker.add_middleware(AsyncIO())
stub_broker.emit_after("process_boot")
dramatiq.set_broker(stub_broker)
for _queue in Queue:
    stub_broker.declare_queue(_queue.value)

# Fixtures PostgreSQL partagées avec les tests de l'API.
from tests.conftest import (  # noqa: E402
    connection,
    database_url,
    migrated_engine,
    postgres_server_url,
    session,
)

from worker.tests.gitserver import GitServer  # noqa: E402

__all__ = ["connection", "database_url", "migrated_engine", "postgres_server_url", "session"]

logging.getLogger("dulwich").setLevel(logging.WARNING)

TEST_ENV = {
    "OPENPARTS_DATABASE_URL": "postgresql+asyncpg://u:p@127.0.0.1:1/openparts",
    "OPENPARTS_VALKEY_URL": "redis://127.0.0.1:1/0",
    "OPENPARTS_MEILI_URL": "http://127.0.0.1:1",
    "OPENPARTS_MEILI_MASTER_KEY": "cle",
    "OPENPARTS_S3_ENDPOINT_URL": "http://127.0.0.1:1",
    "OPENPARTS_S3_ACCESS_KEY_ID": "GK000000000000000000000000",
    "OPENPARTS_S3_SECRET_ACCESS_KEY": "0" * 64,
}


@pytest.fixture(autouse=True)
def settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for key, value in TEST_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def broker() -> Iterator[StubBroker]:
    stub_broker.flush_all()
    yield stub_broker
    stub_broker.flush_all()


@pytest.fixture
def worker(broker: StubBroker) -> Iterator[dramatiq.Worker]:
    instance = dramatiq.Worker(broker, worker_timeout=100)
    instance.start()
    yield instance
    instance.stop()


@pytest.fixture
def fake_server() -> fakeredis.FakeServer:
    return fakeredis.FakeServer()


@pytest.fixture
def fake_valkey(
    monkeypatch: pytest.MonkeyPatch, fake_server: fakeredis.FakeServer
) -> fakeredis.FakeRedis:
    """Remplace le client Valkey des acteurs et de redis.Redis.from_url."""
    client = fakeredis.FakeRedis(server=fake_server, decode_responses=True)
    monkeypatch.setattr("openparts_worker.valkey.get_valkey", lambda: client)

    def from_url(url: str, **kwargs: object) -> fakeredis.FakeRedis:
        return fakeredis.FakeRedis(server=fake_server)

    monkeypatch.setattr("redis.Redis.from_url", from_url)
    return client


@pytest.fixture(scope="session")
def git_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[GitServer]:
    """Serveur git HTTP local, partagé par la session."""
    with GitServer(tmp_path_factory.mktemp("git")).running() as server:
        yield server


@pytest.fixture
def builds_dir(tmp_path: Path) -> Path:
    path = tmp_path / "builds"
    path.mkdir()
    return path


# --------------------------------------------------------------------------- jobs

from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker  # noqa: E402
from tests.fakes import FakeStorage  # noqa: E402

from openparts.config import Settings  # noqa: E402
from openparts_worker.context import WorkerContext  # noqa: E402
from worker.tests.jobfixtures import FakeSandbox  # noqa: E402


@pytest.fixture
def sandbox(builds_dir: Path) -> FakeSandbox:
    return FakeSandbox(builds_dir)


@pytest.fixture
def context(
    connection: AsyncConnection, broker: StubBroker, builds_dir: Path, sandbox: FakeSandbox
) -> WorkerContext:
    """Contexte de worker sur la base de test (transaction annulée à la fin)."""
    settings = Settings.model_validate(
        {
            "database_url": "postgresql+asyncpg://u:p@127.0.0.1:1/x",
            "valkey_url": "redis://127.0.0.1:1/0",
            "meili_url": "http://127.0.0.1:1",
            "meili_master_key": "cle",
            "s3_endpoint_url": "http://127.0.0.1:1",
            "s3_access_key_id": "GK000000000000000000000000",
            "s3_secret_access_key": "0" * 64,
            "builds_dir": builds_dir,
            "insecure_git_hosts": ("gitlocal",),
            "git_timeout_s": 30,
            "max_tags_per_index": 5,
        }
    )
    return WorkerContext(
        settings=settings,
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        storage=FakeStorage(),
        broker=broker,
        sandbox=sandbox,  # type: ignore[arg-type]
    )
