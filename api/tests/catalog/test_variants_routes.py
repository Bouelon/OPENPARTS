"""POST et GET /pieces/{id}/versions/{tag}/variants : le personnalisateur."""

from __future__ import annotations

import datetime as dt
from collections.abc import AsyncIterator

import httpx
import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.db.models import Artifact, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.queue import Queue
from openparts.services.artifacts import BUILD_OUTPUTS, parameters_hash
from tests.fakes import FakeStorage
from tests.helpers import make_settings
from tests.seed import SHA, add_piece, manifest

pytestmark = pytest.mark.db


@pytest.fixture
def broker() -> StubBroker:
    stub = StubBroker()
    for queue in Queue:
        stub.declare_queue(queue.value)
    return stub


def build_client(connection: AsyncConnection, broker: StubBroker, **settings: object) -> Resources:
    return Resources(
        settings=make_settings(**settings),
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        broker=broker,
        storage=FakeStorage(),
    )


@pytest.fixture
async def client(
    connection: AsyncConnection, broker: StubBroker
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(resources=build_client(connection, broker))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            yield http


async def cale(session: AsyncSession) -> Piece:
    return await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])


def path(piece: Piece, tag: str = "v1.0.0") -> str:
    return f"/pieces/{piece.id}/versions/{tag}/variants"


async def test_variante_demandee_puis_construite(
    client: httpx.AsyncClient, session: AsyncSession, broker: StubBroker
) -> None:
    piece = await cale(session)
    response = await client.post(path(piece), json={"parameters": {"largeur": 25}})
    assert response.status_code == 202
    body = response.json()
    expected_hash = parameters_hash({"largeur": 25})
    assert body["parameters_hash"] == expected_hash
    assert body["parameters"] == {"largeur": 25}
    assert (body["status"], body["reference"], body["files"]) == ("building", False, [])
    assert body["build"]["status"] == "queued"
    job = await session.scalar(select(BuildJob).where(BuildJob.parameters_hash == expected_hash))
    assert job is not None
    assert (job.kind, job.parameters) == (JobKind.BUILD, {"largeur": 25})
    assert len(broker.queues[Queue.BUILD.value].queue) == 1

    # Même demande (autre écriture) : même variante, pas de second build.
    again = await client.post(path(piece), json={"parameters": {"largeur": 25.0}})
    assert again.json()["build"]["job_id"] == body["build"]["job_id"]
    assert len(broker.queues[Queue.BUILD.value].queue) == 1

    # Le worker a produit les fichiers : la variante est prête.
    version = await session.get_one(Version, job.version_id)
    job.status = JobStatus.SUCCEEDED
    job.finished_at = dt.datetime.now(dt.UTC)
    for spec in BUILD_OUTPUTS:
        session.add(
            Artifact(
                version_id=version.id,
                build_job_id=job.id,
                kind=spec.kind,
                parameters_hash=expected_hash,
                storage_key=f"pieces/{piece.id}/{version.id}/{expected_hash}/{spec.filename}",
                size_bytes=10,
                sha256=SHA,
                content_type=spec.content_type,
                meta={},
            )
        )
    await session.commit()
    ready = await client.get(f"{path(piece)}/{expected_hash}")
    assert ready.status_code == 200
    data = ready.json()
    assert data["status"] == "ready"
    assert [f["kind"] for f in data["files"]] == ["stl", "3mf", "png"]
    stl = data["files"][0]
    assert stl["filename"] == f"cale-v1.0.0-{expected_hash[:8]}.stl"
    download = await client.get(stl["url"])
    assert f"nom=cale-v1.0.0-{expected_hash[:8]}.stl" in download.headers["location"]
    assert (await client.post(path(piece), json={"parameters": {"largeur": 25}})).status_code == 200

    # La fiche montre toujours le build de référence, pas la variante.
    detail = (await client.get(f"/pieces/{piece.id}")).json()
    assert detail["latest"]["build"]["job_id"] != str(job.id)
    assert detail["latest"]["files"][0]["filename"] == "cale-v1.0.0.stl"


async def test_valeurs_par_defaut(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await cale(session)
    response = await client.post(path(piece), json={"parameters": {"largeur": 10}})
    assert response.status_code == 200
    body = response.json()
    assert (body["reference"], body["status"]) == (True, "ready")
    assert body["files"][0]["filename"] == "cale-v1.0.0.stl"
    assert (
        await session.scalar(select(BuildJob).where(BuildJob.parameters_hash.is_not(None))) is None
    )
    by_hash = await client.get(f"{path(piece)}/{body['parameters_hash']}")
    assert by_hash.json()["reference"] is True


async def test_echec_garde(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await cale(session)
    first = (await client.post(path(piece), json={"parameters": {"largeur": 99}})).json()
    job = await session.get_one(BuildJob, first["build"]["job_id"])
    job.status = JobStatus.FAILED
    job.error = "OpenSCAD a échoué (code 1)"
    await session.commit()
    again = await client.post(path(piece), json={"parameters": {"largeur": 99}})
    assert again.status_code == 200
    assert (again.json()["status"], again.json()["error"]) == (
        "failed",
        "OpenSCAD a échoué (code 1)",
    )
    jobs = await session.scalars(select(BuildJob).where(BuildJob.parameters_hash.is_not(None)))
    assert len(list(jobs)) == 1  # pas de nouveau build


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"parameters": {"hauteur": 3}}, "paramètre inconnu"),
        ({"parameters": {"largeur": "grand"}}, "doit être un nombre"),
    ],
)
async def test_valeurs_refusees(
    client: httpx.AsyncClient, session: AsyncSession, body: dict[str, object], message: str
) -> None:
    piece = await cale(session)
    response = await client.post(path(piece), json=body)
    assert response.status_code == 422
    assert message in response.json()["detail"]


async def test_plafond_de_variantes_en_construction(
    connection: AsyncConnection, broker: StubBroker, session: AsyncSession
) -> None:
    piece = await cale(session)
    app = create_app(resources=build_client(connection, broker, variant_queue_limit=1))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            assert (
                await http.post(path(piece), json={"parameters": {"largeur": 20}})
            ).status_code == 202
            busy = await http.post(path(piece), json={"parameters": {"largeur": 30}})
            assert busy.status_code == 503
            assert busy.headers["retry-after"] == "60"
            # Une variante déjà demandée reste servie.
            assert (
                await http.post(path(piece), json={"parameters": {"largeur": 20}})
            ).status_code == 202


async def test_introuvables(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await cale(session)
    assert (await client.post(path(piece, "v9.0.0"), json={"parameters": {}})).status_code == 404
    assert (await client.get(f"{path(piece)}/{'0' * 64}")).status_code == 404
    piece.hidden_at = dt.datetime.now(dt.UTC)
    await session.commit()
    assert (await client.post(path(piece), json={"parameters": {}})).status_code == 410
