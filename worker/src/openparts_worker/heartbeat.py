"""Battement de cœur des workers dans Valkey.

Chaque processus worker écrit régulièrement la clé
``openparts:worker:<hôte>:<pid>`` avec une durée de vie courte. L'API
(``/health``) et le healthcheck Docker en déduisent qu'un worker tourne.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
from typing import TYPE_CHECKING, Any

import redis
from dramatiq.middleware import Middleware

from openparts.health import WORKER_HEARTBEAT_PREFIX

if TYPE_CHECKING:
    from collections.abc import Callable

    import dramatiq

logger = logging.getLogger(__name__)

INTERVAL_S = 10.0
TTL_S = 30


def heartbeat_key(host: str | None = None, pid: int | None = None) -> str:
    """Clé de battement de cœur d'un processus."""
    return f"{WORKER_HEARTBEAT_PREFIX}{host or socket.gethostname()}:{pid or os.getpid()}"


class Heartbeat(Middleware):
    """Écrit la clé de présence du worker toutes les :data:`INTERVAL_S` secondes."""

    def __init__(
        self,
        valkey_url: str,
        *,
        interval_s: float = INTERVAL_S,
        ttl_s: int = TTL_S,
        client_factory: Callable[[str], redis.Redis] | None = None,
    ) -> None:
        self._url = valkey_url
        self._interval_s = interval_s
        self._ttl_s = ttl_s
        self._client_factory = client_factory or redis.Redis.from_url
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: redis.Redis | None = None
        self._key = ""

    def after_worker_boot(self, broker: dramatiq.Broker, worker: Any) -> None:  # noqa: ARG002
        """Démarre le fil de battement de cœur une fois le worker prêt."""
        self._client = self._client_factory(self._url)
        self._key = heartbeat_key()
        self._stop.clear()
        self.beat()
        self._thread = threading.Thread(target=self._run, name="heartbeat", daemon=True)
        self._thread.start()

    def before_worker_shutdown(self, broker: dramatiq.Broker, worker: Any) -> None:  # noqa: ARG002
        """Arrête le fil et retire la clé : l'arrêt est visible immédiatement."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self._interval_s)
        if self._client is not None:
            try:
                self._client.delete(self._key)
            except redis.RedisError:
                logger.warning("impossible de retirer la clé de présence %s", self._key)
            self._client.close()

    def beat(self) -> None:
        """Écrit la clé de présence une fois."""
        if self._client is None:
            return
        try:
            self._client.set(self._key, "1", ex=self._ttl_s)
        except redis.RedisError as exc:
            logger.warning("battement de cœur impossible : %r", exc)

    def _run(self) -> None:
        while not self._stop.wait(self._interval_s):
            self.beat()
