"""Configuration du broker Dramatiq (Valkey, protocole Redis)."""

from __future__ import annotations

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware import AsyncIO

from openparts.config import Settings, get_settings
from openparts_worker.heartbeat import Heartbeat

NAMESPACE = "openparts"


def create_broker(settings: Settings) -> RedisBroker:
    """Broker Valkey avec prise en charge des acteurs async et battement de cœur."""
    # RedisBroker.__init__ n'est pas annoté dans Dramatiq 2.2.
    broker = RedisBroker(url=str(settings.valkey_url), namespace=NAMESPACE)  # type: ignore[no-untyped-call]
    broker.add_middleware(AsyncIO())
    broker.add_middleware(Heartbeat(str(settings.valkey_url)))
    return broker


def configure_broker(settings: Settings | None = None) -> RedisBroker:
    """Crée le broker et le déclare comme broker global de Dramatiq."""
    broker = create_broker(settings or get_settings())
    dramatiq.set_broker(broker)
    return broker
