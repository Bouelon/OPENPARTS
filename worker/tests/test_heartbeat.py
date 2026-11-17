"""Battement de cœur du worker et healthcheck Docker."""

from __future__ import annotations

import socket
import time

import fakeredis
import pytest
import redis
from dramatiq.brokers.stub import StubBroker

from openparts.health import WORKER_HEARTBEAT_PREFIX
from openparts_worker import healthcheck
from openparts_worker.heartbeat import Heartbeat, heartbeat_key


def _middleware(server: fakeredis.FakeServer, interval_s: float = 0.05) -> Heartbeat:
    return Heartbeat(
        "redis://valkey:6379/0",
        interval_s=interval_s,
        ttl_s=30,
        client_factory=lambda _url: fakeredis.FakeRedis(server=server),
    )


def test_cle_de_presence() -> None:
    assert heartbeat_key("worker-1", 42) == f"{WORKER_HEARTBEAT_PREFIX}worker-1:42"
    assert heartbeat_key().startswith(f"{WORKER_HEARTBEAT_PREFIX}{socket.gethostname()}:")


def test_cycle_de_vie(fake_server: fakeredis.FakeServer) -> None:
    client = fakeredis.FakeRedis(server=fake_server)
    middleware = _middleware(fake_server)
    stub = StubBroker()

    middleware.after_worker_boot(stub, None)
    key = heartbeat_key()
    assert client.get(key) == b"1"
    assert 0 < client.ttl(key) <= 30

    client.delete(key)
    time.sleep(0.2)  # le fil réécrit la clé
    assert client.exists(key)

    middleware.before_worker_shutdown(stub, None)
    assert not client.exists(key)


def test_valkey_indisponible_ne_fait_pas_tomber_le_worker() -> None:
    class Broken(fakeredis.FakeRedis):
        def set(self, *args: object, **kwargs: object) -> None:
            raise redis.ConnectionError("Valkey arrêté")

        def delete(self, *args: object) -> None:  # type: ignore[override]
            raise redis.ConnectionError("Valkey arrêté")

    middleware = Heartbeat("redis://x", client_factory=lambda _url: Broken())
    middleware.after_worker_boot(StubBroker(), None)  # ne lève pas
    middleware.before_worker_shutdown(StubBroker(), None)


@pytest.mark.usefixtures("fake_valkey")
def test_healthcheck(fake_server: fakeredis.FakeServer, capsys: pytest.CaptureFixture[str]) -> None:
    assert healthcheck.main() == 1
    assert "aucun processus worker actif" in capsys.readouterr().err

    fakeredis.FakeRedis(server=fake_server).set(heartbeat_key(pid=1234), "1")
    assert healthcheck.main() == 0


def test_healthcheck_valkey_injoignable(capsys: pytest.CaptureFixture[str]) -> None:
    assert healthcheck.main() == 1  # OPENPARTS_VALKEY_URL pointe vers un port fermé
    assert "Valkey injoignable" in capsys.readouterr().err
