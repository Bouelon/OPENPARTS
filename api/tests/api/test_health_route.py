"""Routes /health et /health/live, avec des vérifications simulées."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping

import httpx
import pytest
from fastapi import FastAPI

from openparts import __version__
from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.health import DependencyError, HealthCheck
from tests.helpers import make_settings


async def _ok() -> None:
    return None


async def _down() -> None:
    raise DependencyError("service arrêté sur 10.0.0.12")


async def _slow() -> None:
    await asyncio.sleep(5)


async def _client(checks: Mapping[str, HealthCheck]) -> AsyncIterator[httpx.AsyncClient]:
    resources = Resources(settings=make_settings(health_timeout_s=0.2), health_checks=checks)
    app: FastAPI = create_app(resources=resources)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture
async def healthy() -> AsyncIterator[httpx.AsyncClient]:
    async for client in _client({"database": _ok, "valkey": _ok}):
        yield client


async def test_tout_va_bien(healthy: httpx.AsyncClient) -> None:
    response = await healthy.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert set(body["checks"]) == {"database", "valkey"}
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["database"]["error"] is None


async def test_une_dependance_en_panne() -> None:
    async for client in _client({"database": _ok, "storage": _down}):
        response = await client.get("/health")
        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "error"
        assert body["checks"]["database"]["status"] == "ok"
        assert body["checks"]["storage"]["status"] == "error"
        assert body["checks"]["storage"]["error"] == "DependencyError"
        # Le message détaillé (adresse interne) n'est pas exposé.
        assert "10.0.0.12" not in response.text


async def test_une_dependance_trop_lente() -> None:
    async for client in _client({"meilisearch": _slow}):
        response = await client.get("/health")
        assert response.status_code == 503
        check = response.json()["checks"]["meilisearch"]
        assert check["error"] == "Timeout"
        assert check["latency_ms"] < 1000


async def test_sonde_de_vivacite(healthy: httpx.AsyncClient) -> None:
    response = await healthy.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_documentation_openapi(healthy: httpx.AsyncClient) -> None:
    schema = (await healthy.get("/openapi.json")).json()
    assert schema["info"]["title"] == "OpenParts"
    assert schema["info"]["license"]["identifier"] == "AGPL-3.0-only"
    assert "503" in schema["paths"]["/health"]["get"]["responses"]
    assert {"/pieces", "/pieces/{piece_id}/jobs", "/jobs/{job_id}"} <= set(schema["paths"])
