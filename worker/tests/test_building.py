"""Build d'une version : clone vérifié, bac à sable, envoi des fichiers, validation en file."""

from __future__ import annotations

import hashlib

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.fakes import FakeStorage

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.queue import Queue
from openparts.services.artifacts import parameters_hash
from openparts_worker.building import build_version
from openparts_worker.context import WorkerContext
from openparts_worker.jobs import run_job
from worker.tests.gitserver import GitServer, Snapshot
from worker.tests.jobfixtures import FakeSandbox
from worker.tests.test_indexing import files, resolver

pytestmark = pytest.mark.db


async def setup_version(
    session: AsyncSession,
    git_server: GitServer,
    name: str,
    *,
    print_settings: dict[str, object] | None = None,
) -> tuple[Piece, Version, BuildJob]:
    url = git_server.add("bd", name, [Snapshot(files("1.0.0"), ["v1.0.0"])])
    from openparts.repo_url import parse_repo_url  # noqa: PLC0415
    from openparts_worker.git import GitLimits, list_tags  # noqa: PLC0415

    repo = parse_repo_url(url, allowed_hosts=(), insecure_hosts=("gitlocal",))
    [tag] = await list_tags(repo, "127.0.0.1", GitLimits(30, 10_000_000))
    piece = Piece(repo_url=url, host="gitlocal", owner="bd", repo=name)
    version = Version(
        piece=piece,
        tag="v1.0.0",
        semver="1.0.0",
        commit_sha=tag.commit_sha,
        manifest={
            "name": "Cale",
            "version": "1.0.0",
            "license": "CC0-1.0",
            "description": "x",
            "entrypoint": "main.scad",
            "authors": [{"name": "Camille"}],
            "parameters": [{"name": "largeur", "type": "number", "default": 10}],
            "print": print_settings,
        },
    )
    job = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add_all([piece, version, job])
    await session.commit()
    return piece, version, job


async def run_build(session: AsyncSession, context: WorkerContext, job: BuildJob) -> None:
    await run_job(
        session,
        str(job.id),
        JobKind.BUILD,
        lambda s, j, log: build_version(s, j, log, context, resolver=resolver),
    )


async def test_build_reussi(
    session: AsyncSession,
    context: WorkerContext,
    git_server: GitServer,
    sandbox: FakeSandbox,
    broker: StubBroker,
) -> None:
    piece, version, job = await setup_version(session, git_server, "ok")
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log

    [(job_id, task, options)] = sandbox.calls
    assert (job_id, task) == (job.id, "openscad")
    assert options == {"entrypoint": "main.scad", "parameters": {"largeur": 10}}

    artifacts = {a.kind: a for a in await session.scalars(select(Artifact))}
    assert set(artifacts) == {ArtifactKind.STL, ArtifactKind.THREEMF, ArtifactKind.PNG}
    stl = artifacts[ArtifactKind.STL]
    params_hash = parameters_hash({"largeur": 10})
    assert stl.parameters_hash == params_hash
    assert stl.storage_key == f"pieces/{piece.id}/{version.id}/{params_hash}/piece.stl"
    assert stl.sha256 == hashlib.sha256(sandbox.stl).hexdigest()
    assert stl.size_bytes == len(sandbox.stl)
    assert stl.build_job_id == job.id

    storage = context.storage
    assert isinstance(storage, FakeStorage)
    assert storage.objects[stl.storage_key] == (sandbox.stl, "model/stl")
    assert storage.objects[artifacts[ArtifactKind.PNG].storage_key][1] == "image/png"

    assert job.result is not None
    assert job.result["parameters_hash"] == params_hash
    validation = await session.scalar(select(BuildJob).where(BuildJob.kind == JobKind.VALIDATE))
    assert validation is not None
    assert validation.status is JobStatus.QUEUED
    assert len(broker.queues[Queue.BUILD.value].queue) == 1
    # Le dossier de travail est nettoyé.
    assert not (context.settings.builds_dir / str(job.id)).exists()


async def test_rebuild_remplace_les_fichiers(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    piece, version, job = await setup_version(session, git_server, "rebuild")
    await run_build(session, context, job)
    again = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add(again)
    await session.commit()
    await run_build(session, context, again)
    assert again.status is JobStatus.SUCCEEDED, again.log
    artifacts = list(await session.scalars(select(Artifact)))
    assert len(artifacts) == 3
    assert {a.build_job_id for a in artifacts} == {again.id}


@pytest.mark.parametrize(
    ("outcome", "message"),
    [
        ("timeout", "délai de 120 s dépassé"),
        ("oom", "mémoire insuffisante"),
        ("error", "OpenSCAD a échoué (code 1)"),
        ("missing", "fichier attendu absent après le build : piece.3mf"),
    ],
)
async def test_echecs_du_build(
    session: AsyncSession,
    context: WorkerContext,
    git_server: GitServer,
    sandbox: FakeSandbox,
    outcome: str,
    message: str,
) -> None:
    sandbox.outcome = outcome
    _, _, job = await setup_version(session, git_server, f"echec-{outcome}")
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert message in job.error
    assert await session.scalar(select(Artifact)) is None
    assert not (context.settings.builds_dir / str(job.id)).exists()
    if outcome == "error":
        assert "syntax error" in job.log


async def test_tag_deplace_apres_indexation(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    _, version, job = await setup_version(session, git_server, "deplace")
    version.commit_sha = "f" * 40
    await session.commit()
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "a été déplacé" in job.error


async def test_fichier_trop_gros(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    sandbox.stl = b"\0" * (context.settings.artifact_max_size_mb * 1024 * 1024 + 1)
    _, _, job = await setup_version(session, git_server, "gros")
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "trop volumineux : piece.stl" in job.error


async def test_bac_a_sable_non_configure(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    context.sandbox = None
    _, _, job = await setup_version(session, git_server, "sans-runner")
    await run_build(session, context, job)
    assert job.error is not None
    assert "OPENPARTS_RUNNER_TOKEN" in job.error
