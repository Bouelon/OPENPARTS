"""Acteurs Dramatiq.

Phase 1 : uniquement ``ping``, qui prouve que la file et le worker
fonctionnent. L'indexation, le build et la validation arrivent en phase 2.
"""

from __future__ import annotations

import dramatiq

from openparts_worker import valkey

PING_PREFIX = "openparts:ping:"
PING_TTL_S = 60


def ping_key(token: str) -> str:
    """Clé où le worker dépose sa réponse à un ping."""
    return f"{PING_PREFIX}{token}"


@dramatiq.actor(queue_name="default", max_retries=0, time_limit=10_000)
def ping(token: str) -> None:
    """Répond « pong » dans Valkey, sous la clé :func:`ping_key`."""
    if not token or len(token) > 64:
        raise ValueError("jeton de ping invalide")
    valkey.get_valkey().set(ping_key(token), "pong", ex=PING_TTL_S)
