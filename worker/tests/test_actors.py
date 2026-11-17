"""Acteur ping, exécuté par un vrai worker Dramatiq sur un broker en mémoire."""

from __future__ import annotations

import dramatiq
import fakeredis
import pytest
from dramatiq.brokers.stub import StubBroker

from openparts_worker.actors import PING_TTL_S, ping, ping_key


def test_ping_repond_pong(
    broker: StubBroker, worker: dramatiq.Worker, fake_valkey: fakeredis.FakeRedis
) -> None:
    ping.send("jeton")
    broker.join(ping.queue_name)
    worker.join()
    assert fake_valkey.get(ping_key("jeton")) == "pong"
    assert 0 < fake_valkey.ttl(ping_key("jeton")) <= PING_TTL_S


@pytest.mark.parametrize("token", ["", "x" * 65])
@pytest.mark.usefixtures("worker", "fake_valkey")
def test_ping_refuse_un_jeton_invalide(broker: StubBroker, token: str) -> None:
    ping.send(token)
    with pytest.raises(ValueError, match="jeton de ping invalide"):
        broker.join(ping.queue_name)


def test_ping_ne_reessaie_pas() -> None:
    assert ping.options["max_retries"] == 0
