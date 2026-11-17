"""Healthcheck Docker : ``python -m openparts_worker.healthcheck``.

Réussit si un processus worker de ce conteneur a écrit sa clé de présence.
"""

from __future__ import annotations

import socket
import sys

import redis

from openparts.config import get_settings
from openparts.health import WORKER_HEARTBEAT_PREFIX


def main() -> int:
    """0 si au moins un processus de ce conteneur est vivant, 1 sinon."""
    pattern = f"{WORKER_HEARTBEAT_PREFIX}{socket.gethostname()}:*"
    try:
        client = redis.Redis.from_url(str(get_settings().valkey_url), socket_timeout=3)
        alive = next(iter(client.scan_iter(match=pattern, count=100)), None) is not None
    except redis.RedisError as exc:
        print(f"Valkey injoignable : {exc}", file=sys.stderr)
        return 1
    if not alive:
        print("aucun processus worker actif", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
