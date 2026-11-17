"""Configuration du broker Dramatiq côté worker."""

from __future__ import annotations

from typing import TYPE_CHECKING

import dramatiq
from dramatiq.middleware import AsyncIO

from openparts.config import Settings, get_settings
from openparts.queue import NAMESPACE
from openparts.queue import create_broker as create_queue_broker
from openparts_worker.heartbeat import Heartbeat

if TYPE_CHECKING:
    from dramatiq.brokers.redis import RedisBroker

__all__ = ["NAMESPACE", "configure_broker", "create_broker"]


def create_broker(settings: Settings) -> RedisBroker:
    """Broker Valkey avec prise en charge des acteurs async et battement de cœur."""
    broker = create_queue_broker(settings)
    broker.add_middleware(AsyncIO())
    broker.add_middleware(Heartbeat(str(settings.valkey_url)))
    return broker


def configure_broker(settings: Settings | None = None) -> RedisBroker:
    """Crée le broker et le déclare comme broker global de Dramatiq."""
    broker = create_broker(settings or get_settings())
    dramatiq.set_broker(broker)
    return broker
