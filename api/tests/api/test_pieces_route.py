"""POST /pieces, GET /pieces/{id}/jobs et GET /jobs/{id}, sur un vrai PostgreSQL."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.queue import Queue
from tests.fakes import FakeStorage
from tests.helpers import make_settings

pytestmark = pytest.mark.db

SHA = hashlib.sha256(b"x").hexdigest()


@pytest.fixture
def broker() -> StubBroker:
    stub = StubBroker()
    for queue in Queue:
        stub.declare_queue(queue.value)
    return stub


@pytest.fixture
async def client(
    connection: AsyncConnection, broker: StubBroker
) -> AsyncIterator[httpx.AsyncClient]:
    """API branchée sur la connexion de test (transaction annulée à la fin)."""
    from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: PLC0415

    sessionmaker = async_sessionmaker(
        bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )
    resources = Resources(
        settings=make_settings(insecure_git_hosts=("git-examples",)),
        sessionmaker=sessionmaker,
        broker=broker,
        storage=FakeStorage(),
    )
    app = create_app(resources=resources)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            yield http


async def test_ajout_d_une_piece(client: httpx.AsyncClient, broker: StubBroker) -> None:
    response = await client.post(
        "/pieces", json={"repo_url": "https://github.com/Atelier/Cale.git"}
    )
    assert response.status_code == 202
    body = response.json()
    assert body["created"] is True
    assert body["queued"] is True
    assert body["piece"]["slug"] == "github.com/atelier/cale"
    assert body["piece"]["repo_url"] == "https://github.com/atelier/cale"
    assert body["piece"]["name"] is None
    assert body["job"]["kind"] == "index"
    assert body["job"]["status"] == "queued"

    [message] = broker.queues[Queue.INDEX.value].queue
    assert message is not None
    assert b"index_piece" in message
    assert body["job"]["id"].encode() in message


async def test_pas_de_seconde_indexation_en_parallele(
    client: httpx.AsyncClient, broker: StubBroker
) -> None:
    first = (await client.post("/pieces", json={"repo_url": "https://github.com/a/b"})).json()
    again = await client.post("/pieces", json={"repo_url": "https://github.com/A/B/"})
    assert again.status_code == 200
    body = again.json()
    assert body["created"] is False
    assert body["queued"] is False
    assert body["job"]["id"] == first["job"]["id"]
    assert len(broker.queues[Queue.INDEX.value].queue) == 1


async def test_reindexation_apres_la_fin_du_job(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    first = (await client.post("/pieces", json={"repo_url": "https://github.com/a/b"})).json()
    job = await session.get_one(BuildJob, uuid.UUID(first["job"]["id"]))
    job.status = JobStatus.SUCCEEDED
    await session.commit()

    again = await client.post("/pieces", json={"repo_url": "https://github.com/a/b"})
    assert again.status_code == 202
    assert again.json()["job"]["id"] != first["job"]["id"]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://github.com/a/b", "https://"),
        ("https://intranet.local/a/b", "pas un nom de domaine public"),
        ("https://github.com/a", "chemin attendu"),
    ],
)
async def test_url_refusee(client: httpx.AsyncClient, url: str, message: str) -> None:
    response = await client.post("/pieces", json={"repo_url": url})
    assert response.status_code == 422
    assert message in response.json()["detail"]


async def test_hote_de_developpement(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/pieces", json={"repo_url": "http://git-examples:8080/openparts/cale"}
    )
    assert response.status_code == 202


async def test_corps_invalide(client: httpx.AsyncClient) -> None:
    assert (await client.post("/pieces", json={"url": "x"})).status_code == 422


async def test_jobs_d_une_piece(client: httpx.AsyncClient) -> None:
    body = (await client.post("/pieces", json={"repo_url": "https://github.com/a/b"})).json()
    jobs = (await client.get(f"/pieces/{body['piece']['id']}/jobs")).json()
    assert [j["id"] for j in jobs] == [body["job"]["id"]]
    missing = await client.get(f"/pieces/{uuid.uuid4()}/jobs")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "pièce introuvable"


async def test_detail_d_un_job_avec_fichiers(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    piece = Piece(repo_url="https://github.com/a/cale", host="github.com", owner="a", repo="cale")
    version = Version(piece=piece, tag="v1.0.0", semver="1.0.0", commit_sha="a" * 40, manifest={})
    job = BuildJob(
        kind=JobKind.BUILD,
        status=JobStatus.SUCCEEDED,
        piece=piece,
        version=version,
        log="[12:00:00] terminé",
        result={"duration_s": 1.2},
    )
    session.add_all([piece, version, job])
    await session.flush()
    session.add(
        Artifact(
            version_id=version.id,
            build_job_id=job.id,
            kind=ArtifactKind.STL,
            parameters_hash=SHA,
            storage_key="pieces/x/piece.stl",
            size_bytes=684,
            sha256=SHA,
            content_type="model/stl",
            meta={},
        )
    )
    await session.commit()

    response = await client.get(f"/jobs/{job.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["log"] == "[12:00:00] terminé"
    assert body["result"] == {"duration_s": 1.2}
    [artifact] = body["artifacts"]
    assert artifact["kind"] == "stl"
    assert artifact["download_url"] == (
        "https://stockage.test/pieces/x/piece.stl?nom=cale-v1.0.0.stl&ttl=900"
    )


async def test_sources_archivees_par_une_indexation(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    """Un job d'indexation, sans version propre, archive la source de plusieurs versions."""
    piece = Piece(repo_url="https://github.com/a/cale", host="github.com", owner="a", repo="cale")
    job = BuildJob(kind=JobKind.INDEX, status=JobStatus.SUCCEEDED, piece=piece)
    versions = [
        Version(piece=piece, tag=tag, semver=tag[1:], commit_sha="a" * 40, manifest={})
        for tag in ("v1.0.0", "v1.1.0")
    ]
    session.add_all([piece, job, *versions])
    await session.flush()
    for version in versions:
        session.add(
            Artifact(
                version_id=version.id,
                build_job_id=job.id,
                kind=ArtifactKind.SOURCE,
                parameters_hash="0" * 64,
                storage_key=f"pieces/x/{version.tag}/source.tar.gz",
                size_bytes=10,
                sha256=SHA,
                content_type="application/gzip",
                meta={},
            )
        )
    await session.commit()

    body = (await client.get(f"/jobs/{job.id}")).json()
    names = sorted(a["download_url"].split("nom=")[1].split("&")[0] for a in body["artifacts"])
    assert names == ["cale-v1.0.0-source.tar.gz", "cale-v1.1.0-source.tar.gz"]

    # Pièce retirée : plus de lien de téléchargement.
    piece.hidden_at = job.created_at
    await session.commit()
    body = (await client.get(f"/jobs/{job.id}")).json()
    assert {a["download_url"] for a in body["artifacts"]} == {None}


async def test_job_introuvable(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/jobs/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["detail"] == "job introuvable"
    assert (await client.get("/jobs/pas-un-uuid")).status_code == 422
