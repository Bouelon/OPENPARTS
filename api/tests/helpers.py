"""Outils communs aux tests de l'API."""

from __future__ import annotations

from typing import Any

from openparts.config import Settings


def make_settings(**overrides: Any) -> Settings:
    """Paramètres complets pointant vers des services fictifs (ports fermés)."""
    values: dict[str, Any] = {
        "environment": "test",
        "database_url": "postgresql+asyncpg://openparts:x@127.0.0.1:1/openparts",
        "valkey_url": "redis://127.0.0.1:1/0",
        "meili_url": "http://127.0.0.1:1",
        "meili_master_key": "cle-de-test",
        "s3_endpoint_url": "http://127.0.0.1:1",
        "s3_access_key_id": "GK000000000000000000000000",
        "s3_secret_access_key": "0" * 64,
        "health_timeout_s": 1.0,
        **overrides,
    }
    return Settings.model_validate(values)
