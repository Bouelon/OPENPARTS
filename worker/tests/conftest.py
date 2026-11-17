"""Fixtures du worker : broker Dramatiq en mémoire et Valkey simulé (fakeredis)."""

from __future__ import annotations

from collections.abc import Iterator

import dramatiq
import fakeredis
import pytest
from dramatiq.brokers.stub import StubBroker
from dramatiq.middleware import AsyncIO

from openparts.config import get_settings

# Le broker doit exister avant l'import des acteurs.
stub_broker = StubBroker()
stub_broker.add_middleware(AsyncIO())
stub_broker.emit_after("process_boot")
dramatiq.set_broker(stub_broker)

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
