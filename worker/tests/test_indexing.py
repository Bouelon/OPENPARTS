"""Indexation : une version par tag, avec un vrai serveur git et une vraie base."""

from __future__ import annotations

from typing import Any

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece, Version
from openparts.queue import Queue
from openparts_worker.context import WorkerContext
from openparts_worker.indexing import index_piece
from openparts_worker.jobs import run_job
from worker.tests.gitserver import GitServer, Snapshot

pytestmark = pytest.mark.db

SCAD = b"largeur = 10;\ncube([largeur, 5, 2]);\n"


def manifest(
    version: str, *, name: str = "Cale", entrypoint: str = "main.scad", extra: str = ""
) -> bytes:
    return (
        f"name: {name}\nversion: {version}\nlicense: CC0-1.0\ndescription: Une cale.\n"
        f"entrypoint: {entrypoint}\nauthors: [Camille]\ntags: [maison]\n{extra}"
    ).encode()


def files(version: str, **kwargs: Any) -> dict[str, bytes]:
    return {"piece.yaml": manifest(version, **kwargs), "main.scad": SCAD}


async def resolver(host: str, port: int) -> list[str]:
    return ["127.0.0.1"]


async def index(session: AsyncSession, context: WorkerContext, url: str) -> tuple[Piece, BuildJob]:
    piece = Piece(
        repo_url=url,
        host="gitlocal",
        owner=url.split("/")[-2],
        repo=url.rsplit("/", maxsplit=1)[-1],
    )
    job = BuildJob(kind=JobKind.INDEX, piece=piece)
    session.add_all([piece, job])
    await session.commit()
    await run_job(
        session,
        str(job.id),
        JobKind.INDEX,
        lambda s, j, log: index_piece(s, j, log, context, resolver=resolver),
    )
    return piece, job


async def versions_of(session: AsyncSession, piece: Piece) -> list[str]:
    rows = await session.scalars(select(Version.tag).where(Version.piece_id == piece.id))
    return sorted(rows)


async def test_une_version_par_tag(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, broker: StubBroker
) -> None:
    url = git_server.add(
        "ix",
        "deux-tags",
        [
            Snapshot(files("1.0.0"), ["v1.0.0"], annotated=True),
            Snapshot(files("1.1.0", name="Cale v2", extra="material: [PETG]\n"), ["v1.1.0", "dev"]),
        ],
    )
    piece, job = await index(session, context, url)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert await versions_of(session, piece) == ["v1.0.0", "v1.1.0"]
    assert job.result is not None
    assert job.result["created"] == ["v1.0.0", "v1.1.0"]
    assert len(job.result["builds"]) == 2
    assert "dev" in job.log  # tag ignoré signalé

    # La pièce reprend les métadonnées de la version la plus récente.
    assert piece.name == "Cale v2"
    assert piece.license == "CC0-1.0"
    assert piece.tags == ["maison"]
    assert piece.indexed_at is not None

    version = await session.scalar(select(Version).where(Version.tag == "v1.1.0"))
    assert version is not None
    assert version.semver == "1.1.0"
    assert len(version.commit_sha) == 40
    assert version.manifest["material"] == ["PETG"]

    builds = list(await session.scalars(select(BuildJob).where(BuildJob.kind == JobKind.BUILD)))
    assert {b.status for b in builds} == {JobStatus.QUEUED}
    assert len(broker.queues[Queue.BUILD.value].queue) == 2


async def test_reindexation_sans_nouveau_tag(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("ix", "stable", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    piece, _ = await index(session, context, url)
    second = BuildJob(kind=JobKind.INDEX, piece=piece)
    session.add(second)
    await session.commit()
    await run_job(
        session,
        str(second.id),
        JobKind.INDEX,
        lambda s, j, log: index_piece(s, j, log, context, resolver=resolver),
    )
    assert second.status is JobStatus.SUCCEEDED
    assert second.result is not None
    assert second.result["created"] == []
    assert second.result["unchanged"] == ["v1.0.0"]


async def test_tag_deplace_signale(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("ix", "deplace", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    piece, _ = await index(session, context, url)
    git_server.replace("ix", "deplace", [Snapshot(files("1.0.0", name="Autre"), ["v1.0.0"])])
    again = BuildJob(kind=JobKind.INDEX, piece=piece)
    session.add(again)
    await session.commit()
    await run_job(
        session,
        str(again.id),
        JobKind.INDEX,
        lambda s, j, log: index_piece(s, j, log, context, resolver=resolver),
    )
    assert "déplacé" in again.log
    assert piece.name == "Cale"  # version d'origine conservée


async def test_erreurs_par_tag(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add(
        "ix",
        "erreurs",
        [
            Snapshot(files("1.0.0"), ["v1.0.0"]),
            Snapshot(
                {
                    "piece.yaml": manifest("1.1.0").replace(b"license: CC0-1.0", b"license: Libre"),
                    "main.scad": SCAD,
                },
                ["v1.1.0"],
            ),
            Snapshot(files("1.2.0"), ["v1.3.0"]),
            Snapshot({"piece.yaml": manifest("1.4.0", entrypoint="absent.scad")}, ["v1.4.0"]),
            Snapshot({"main.scad": SCAD}, ["v1.5.0"]),
        ],
    )
    piece, job = await index(session, context, url)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert await versions_of(session, piece) == ["v1.0.0"]
    assert job.result is not None
    errors = {e["tag"]: e for e in job.result["errors"]}
    assert errors["v1.1.0"]["message"] == "manifeste invalide"
    assert errors["v1.1.0"]["issues"][0]["path"] == "license"
    assert "ne correspond pas" in errors["v1.3.0"]["message"]
    assert "point d'entrée introuvable" in errors["v1.4.0"]["message"]
    assert "piece.yaml absent" in errors["v1.5.0"]["message"]


async def test_aucune_version_valide(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("ix", "invalide", [Snapshot(files("2.0.0"), ["v1.0.0"])])
    _, job = await index(session, context, url)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert job.error.startswith("aucune version valide ; tag « v1.0.0 »")


async def test_aucun_tag_de_version(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("ix", "sans-tag", [Snapshot(files("1.0.0"), ["brouillon"])])
    _, job = await index(session, context, url)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "aucun tag de version" in job.error


async def test_limite_de_tags_par_indexation(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    snapshots = [Snapshot(files(f"1.{i}.0"), [f"v1.{i}.0"]) for i in range(7)]
    url = git_server.add("ix", "nombreux", snapshots)
    piece, job = await index(session, context, url)
    # max_tags_per_index = 5 : les 5 plus récents.
    assert await versions_of(session, piece) == [f"v1.{i}.0" for i in range(2, 7)]
    assert "2 ancien(s) tag(s)" in job.log


async def test_url_devenue_interdite(session: AsyncSession, context: WorkerContext) -> None:
    _, job = await index(session, context, "https://sourcehut.example/a/b")
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "hôte non autorisé" in job.error
