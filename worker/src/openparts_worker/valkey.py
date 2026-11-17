"""Client Valkey synchrone partagé par les acteurs d'un processus."""

from __future__ import annotations

from functools import lru_cache

import redis

from openparts.config import get_settings


@lru_cache(maxsize=1)
def get_valkey() -> redis.Redis:
    """Client Valkey du processus (réutilise ses connexions)."""
    return redis.Redis.from_url(str(get_settings().valkey_url), decode_responses=True)
