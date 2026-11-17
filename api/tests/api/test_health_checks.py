"""Vérifications de santé réelles, contre de vraies dépendances ou des doublures."""

from __future__ import annotations

import httpx
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber
from fakeredis import FakeAsyncRedis
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from openparts.api.app import create_app
from openparts.health import (
    WORKER_HEARTBEAT_PREFIX,
    DependencyError,
    database_check,
    meilisearch_check,
    run_checks,
    storage_check,
    valkey_check,
    worker_check,
)
from openparts.storage import create_s3_client
from tests.helpers import make_settings


@pytest.mark.db
async def test_base_migree(migrated_engine: AsyncEngine) -> None:
    await database_check(migrated_engine)()


@pytest.mark.db
async def test_base_non_migree(database_url: str) -> None:
    engine = create_async_engine(database_url.rsplit("/", 1)[0] + "/postgres")
    try:
        with pytest.raises(Exception, match="alembic_version"):
            await database_check(engine)()
    finally:
        await engine.dispose()


async def test_valkey_injoignable() -> None:
    client = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.5)
    try:
        [result] = (await run_checks({"valkey": valkey_check(client)}, limit_s=1)).values()
    finally:
        await client.aclose()
    assert result.status == "error"
    assert result.error == "ConnectionError"


async def test_worker_present_ou_absent() -> None:
    client = FakeAsyncRedis()
    check = worker_check(client)
    with pytest.raises(DependencyError, match="aucun worker actif"):
        await check()
    await client.set(f"{WORKER_HEARTBEAT_PREFIX}worker-1:7", "1", ex=30)
    await check()
    await client.aclose()


@pytest.mark.parametrize(("status", "ok"), [(200, True), (401, False), (503, False)])
async def test_meilisearch(status: int, ok: bool) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json={"pkgVersion": "1.57.0"})

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://meili",
        headers={"Authorization": "Bearer cle"},
    ) as client:
        check = meilisearch_check(client)
        if ok:
            await check()
        else:
            with pytest.raises(DependencyError, match=f"HTTP {status}"):
                await check()
    assert seen[0].url.path == "/version"
    assert seen[0].headers["Authorization"] == "Bearer cle"


async def test_stockage_bucket_present() -> None:
    client = create_s3_client(make_settings())
    with Stubber(client) as stub:
        stub.add_response("head_bucket", {}, {"Bucket": "openparts"})
        await storage_check(client, "openparts")()
        stub.assert_no_pending_responses()


async def test_stockage_bucket_absent() -> None:
    client = create_s3_client(make_settings())
    with Stubber(client) as stub:
        stub.add_client_error("head_bucket", "NoSuchBucket", http_status_code=404)
        with pytest.raises(ClientError):
            await storage_check(client, "openparts")()


def test_client_s3_adressage_par_chemin() -> None:
    client = create_s3_client(make_settings(s3_endpoint_url="http://garage:3900"))
    url = client.generate_presigned_url(
        "get_object", Params={"Bucket": "openparts", "Key": "a.stl"}, ExpiresIn=60
    )
    assert url.startswith("http://garage:3900/openparts/a.stl?")


@pytest.mark.db
@pytest.mark.usefixtures("migrated_engine")
async def test_application_reelle_sans_dependances_externes(database_url: str) -> None:
    """Cycle de vie complet : la base répond, les autres services sont injoignables."""
    app = create_app(make_settings(database_url=database_url, health_timeout_s=1.0))
    # Les ressources réelles sont ouvertes au démarrage (connexion paresseuse à Valkey et S3).
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
    assert response.status_code == 503
    checks = response.json()["checks"]
    assert set(checks) == {"database", "valkey", "meilisearch", "storage", "worker"}
    assert checks["database"]["status"] == "ok"
    for name in ("valkey", "meilisearch", "storage", "worker"):
        assert checks[name]["status"] == "error", name
