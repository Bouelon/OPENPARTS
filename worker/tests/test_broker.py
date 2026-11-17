"""Configuration du broker et commande de ping de bout en bout."""

from __future__ import annotations

import dramatiq
import fakeredis
import pytest
from dramatiq.brokers.redis import RedisBroker
from dramatiq.brokers.stub import StubBroker
from dramatiq.middleware import AsyncIO

from openparts.config import get_settings
from openparts_worker import ping as ping_command
from openparts_worker.broker import NAMESPACE, configure_broker, create_broker
from openparts_worker.heartbeat import Heartbeat


def test_broker_valkey() -> None:
    broker = create_broker(get_settings())
    assert isinstance(broker, RedisBroker)
    assert broker.namespace == NAMESPACE
    kinds = {type(m) for m in broker.middleware}
    assert {AsyncIO, Heartbeat} <= kinds


def test_configure_broker_definit_le_broker_global(broker: StubBroker) -> None:
    try:
        configured = configure_broker()
        assert dramatiq.get_broker() is configured
    finally:
        dramatiq.set_broker(broker)


@pytest.mark.usefixtures("worker")
def test_commande_ping(
    monkeypatch: pytest.MonkeyPatch,
    broker: StubBroker,
    fake_valkey: fakeredis.FakeRedis,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("openparts_worker.broker.configure_broker", lambda: broker)
    assert ping_command.main(timeout_s=5) == 0
    assert "pong reçu" in capsys.readouterr().out
    assert fake_valkey.keys("openparts:ping:*")


@pytest.mark.usefixtures("fake_valkey")
def test_commande_ping_sans_worker(
    monkeypatch: pytest.MonkeyPatch, broker: StubBroker, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("openparts_worker.broker.configure_broker", lambda: broker)
    assert ping_command.main(timeout_s=0.3) == 1
    assert "aucune réponse" in capsys.readouterr().err
