"""Build d'une version : clone vérifié, bac à sable, envoi des fichiers, validation en file."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.fakes import FakeStorage

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.manifest import Manifest
from openparts.queue import Queue
from openparts.services.artifacts import SOURCE_PARAMETERS_HASH, parameters_hash, source_key
from openparts_worker.archive import make_archive, sha256_of
from openparts_worker.building import build_version, file_metadata
from openparts_worker.context import WorkerContext
from openparts_worker.jobs import run_job
from worker.tests.gitserver import GitServer
from worker.tests.jobfixtures import FakeSandbox
from worker.tests.test_indexing import files

pytestmark = pytest.mark.db


def archive_of(content: dict[str, bytes], dest: Path) -> None:
    """Archive de source comme celle de l'indexation."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "src"
        for name, data in content.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(data)
        make_archive(root, dest, "cale-v1.0.0")


async def setup_version(
    session: AsyncSession,
    context: WorkerContext,
    name: str,
    *,
    print_settings: dict[str, object] | None = None,
    image: str | None = None,
    content: dict[str, bytes] | None = None,
    archive: bytes | None = None,
) -> tuple[Piece, Version, BuildJob]:
    """Version indexée, avec sa source archivée dans le stockage."""
    piece = Piece(
        repo_url=f"https://forge.example.org/bd/{name}",
        host="forge.example.org",
        owner="bd",
        repo=name,
    )
    version = Version(
        piece=piece,
        tag="v1.0.0",
        semver="1.0.0",
        commit_sha="a" * 40,
        manifest={
            "name": "Cale",
            "version": "1.0.0",
            "license": "CC0-1.0",
            "description": "x",
            "entrypoint": "main.scad",
            "authors": [{"name": "Camille"}],
            "parameters": [{"name": "largeur", "type": "number", "default": 10}],
            "print": print_settings,
            "image": image,
        },
    )
    job = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add_all([piece, version, job])
    await session.flush()
    path = context.settings.builds_dir / f"{name}.tar.gz"
    if archive is None:
        archive_of(content or files("1.0.0"), path)
    else:
        path.write_bytes(archive)
    storage = context.storage
    assert isinstance(storage, FakeStorage)
    key = source_key(piece.id, version.id)
    storage.put(key, path, "application/gzip")
    session.add(
        Artifact(
            version_id=version.id,
            kind=ArtifactKind.SOURCE,
            parameters_hash=SOURCE_PARAMETERS_HASH,
            storage_key=key,
            size_bytes=path.stat().st_size,
            sha256=sha256_of(path),
            content_type="application/gzip",
            meta={},
        )
    )
    path.unlink()
    await session.commit()
    return piece, version, job


async def run_build(session: AsyncSession, context: WorkerContext, job: BuildJob) -> None:
    await run_job(
        session,
        str(job.id),
        JobKind.BUILD,
        lambda s, j, log: build_version(s, j, log, context),
    )


async def test_build_reussi(
    session: AsyncSession,
    context: WorkerContext,
    git_server: GitServer,
    sandbox: FakeSandbox,
    broker: StubBroker,
) -> None:
    piece, version, job = await setup_version(session, context, "ok")
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log

    [(job_id, task, options)] = sandbox.calls
    assert (job_id, task) == (job.id, "openscad")
    metadata = options.pop("metadata")
    assert options == {"entrypoint": "main.scad", "parameters": {"largeur": 10}}
    # Attribution inscrite dans le 3MF : auteur, licence, source exacte.
    assert metadata["designer"] == "Camille"
    assert metadata["license-terms"] == "CC0-1.0"
    assert metadata["title"] == "Cale"
    assert (
        f"{piece.repo_url} ({version.tag}, commit {version.commit_sha})" in metadata["description"]
    )
    assert "Paramètres" not in metadata["description"]
    assert "D'après" not in metadata["description"]  # pièce originale (pas de forked_from)

    artifacts = {a.kind: a for a in await session.scalars(select(Artifact))}
    assert set(artifacts) == {
        ArtifactKind.STL,
        ArtifactKind.THREEMF,
        ArtifactKind.PNG,
        ArtifactKind.SOURCE,
    }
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
    piece, version, job = await setup_version(session, context, "rebuild")
    await run_build(session, context, job)
    again = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add(again)
    await session.commit()
    await run_build(session, context, again)
    assert again.status is JobStatus.SUCCEEDED, again.log
    artifacts = list(
        await session.scalars(select(Artifact).where(Artifact.kind != ArtifactKind.SOURCE))
    )
    assert len(artifacts) == 3
    assert {a.build_job_id for a in artifacts} == {again.id}
    # La source archivée n'est jamais remplacée par un build.
    source = await session.scalar(select(Artifact).where(Artifact.kind == ArtifactKind.SOURCE))
    assert source is not None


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
    _, _, job = await setup_version(session, context, f"echec-{outcome}")
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert message in job.error
    assert (
        await session.scalar(select(Artifact).where(Artifact.kind != ArtifactKind.SOURCE)) is None
    )
    assert not (context.settings.builds_dir / str(job.id)).exists()
    if outcome == "error":
        assert "syntax error" in job.log


async def test_build_depuis_la_source_archivee(
    session: AsyncSession, context: WorkerContext, sandbox: FakeSandbox
) -> None:
    """Le build ne contacte pas le dépôt (ici injoignable) : il part de l'archive."""
    content = {**files("1.0.0"), "lib/outils.scad": b"module m() {}\n"}
    _, _, job = await setup_version(session, context, "archive", content=content)
    seen: dict[str, bytes] = {}
    original = sandbox.run

    async def run(job_id: object, task: str, **options: object):  # type: ignore[no-untyped-def]
        src = context.settings.builds_dir / str(job_id) / "src"
        seen.update(
            {p.relative_to(src).as_posix(): p.read_bytes() for p in src.rglob("*") if p.is_file()}
        )
        return await original(job_id, task, **options)  # type: ignore[arg-type]

    sandbox.run = run  # type: ignore[method-assign]
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert seen == content
    assert "source archivée extraite" in job.log


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


async def test_image_de_l_auteur(
    session: AsyncSession, context: WorkerContext, sandbox: FakeSandbox
) -> None:
    content = {**files("1.0.0"), "photos/cale.png": PNG}
    _, _, job = await setup_version(
        session, context, "image", image="photos/cale.png", content=content
    )
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log
    artifacts = {a.kind: a for a in await session.scalars(select(Artifact))}
    image = artifacts[ArtifactKind.IMAGE]
    assert image.content_type == "image/png"
    assert image.sha256 == hashlib.sha256(PNG).hexdigest()
    storage = context.storage
    assert isinstance(storage, FakeStorage)
    assert storage.objects[image.storage_key] == (PNG, "image/png")
    assert ArtifactKind.PNG in artifacts  # le rendu reste produit (pièces semblables)


async def test_image_invalide_ignoree(
    session: AsyncSession, context: WorkerContext, sandbox: FakeSandbox
) -> None:
    content = {**files("1.0.0"), "cale.png": b"<svg onload=alert(1)>"}
    _, _, job = await setup_version(session, context, "faux-png", image="cale.png", content=content)
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log
    kinds = {a.kind for a in await session.scalars(select(Artifact))}
    assert ArtifactKind.IMAGE not in kinds
    assert "image de l'auteur ignorée" in job.log
    assert "PNG, un JPEG ou un WebP" in job.log


async def test_source_non_archivee(session: AsyncSession, context: WorkerContext) -> None:
    _, version, job = await setup_version(session, context, "sans-source")
    await session.execute(
        delete(Artifact).where(
            Artifact.version_id == version.id, Artifact.kind == ArtifactKind.SOURCE
        )
    )
    await session.commit()
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "relancez l'indexation" in job.error


async def test_archive_alteree(session: AsyncSession, context: WorkerContext) -> None:
    _, version, job = await setup_version(session, context, "alteree")
    source = await session.scalar(
        select(Artifact).where(
            Artifact.version_id == version.id, Artifact.kind == ArtifactKind.SOURCE
        )
    )
    assert source is not None
    source.sha256 = "0" * 64
    await session.commit()
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "altérée" in job.error


async def test_archive_illisible(session: AsyncSession, context: WorkerContext) -> None:
    _, _, job = await setup_version(session, context, "illisible", archive=b"pas une archive")
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "illisible" in job.error


async def test_fichier_trop_gros(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, sandbox: FakeSandbox
) -> None:
    sandbox.stl = b"\0" * (context.settings.artifact_max_size_mb * 1024 * 1024 + 1)
    _, _, job = await setup_version(session, context, "gros")
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "trop volumineux : piece.stl" in job.error


async def test_bac_a_sable_non_configure(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    context.sandbox = None
    _, _, job = await setup_version(session, context, "sans-runner")
    await run_build(session, context, job)
    assert job.error is not None
    assert "OPENPARTS_RUNNER_TOKEN" in job.error


# --------------------------------------------------------------------------- variantes


async def test_build_d_une_variante(
    session: AsyncSession,
    context: WorkerContext,
    sandbox: FakeSandbox,
    broker: StubBroker,
) -> None:
    piece, version, reference = await setup_version(session, context, "variante")
    await run_build(session, context, reference)
    params = {"largeur": 25}
    variant_hash = parameters_hash(params)
    job = BuildJob(
        kind=JobKind.BUILD,
        piece=piece,
        version=version,
        parameters=params,
        parameters_hash=variant_hash,
    )
    session.add(job)
    await session.commit()
    await run_build(session, context, job)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert f"variante {variant_hash[:12]}" in job.log

    _, task, options = sandbox.calls[-1]
    assert (task, options["parameters"]) == ("openscad", {"largeur": 25})
    assert "Paramètres : largeur=25." in options["metadata"]["description"]
    variant_files = list(
        await session.scalars(select(Artifact).where(Artifact.parameters_hash == variant_hash))
    )
    assert {a.kind for a in variant_files} == {
        ArtifactKind.STL,
        ArtifactKind.THREEMF,
        ArtifactKind.PNG,
    }
    assert all(f"/{variant_hash}/" in a.storage_key for a in variant_files)
    # Les fichiers de référence sont intacts.
    reference_files = list(
        await session.scalars(
            select(Artifact).where(Artifact.parameters_hash == parameters_hash({"largeur": 10}))
        )
    )
    assert len(reference_files) == 3

    validation = await session.scalar(
        select(BuildJob).where(
            BuildJob.kind == JobKind.VALIDATE, BuildJob.parameters_hash == variant_hash
        )
    )
    assert validation is not None
    assert validation.parameters == params


async def test_variante_alteree_refusee(
    session: AsyncSession, context: WorkerContext, sandbox: FakeSandbox
) -> None:
    piece, version, _ = await setup_version(session, context, "alteree-variante")
    job = BuildJob(
        kind=JobKind.BUILD,
        piece=piece,
        version=version,
        parameters={"largeur": 25},
        parameters_hash="f" * 64,
    )
    session.add(job)
    await session.commit()
    await run_build(session, context, job)
    assert job.status is JobStatus.FAILED
    assert job.error == "empreinte de la variante incohérente"
    assert sandbox.calls == []

    unknown = BuildJob(
        kind=JobKind.BUILD,
        piece=piece,
        version=version,
        parameters={"inconnu": 1},
        parameters_hash=parameters_hash({"inconnu": 1}),
    )
    session.add(unknown)
    await session.commit()
    await run_build(session, context, unknown)
    assert unknown.error is not None
    assert "paramètre inconnu" in unknown.error


def test_metadonnees_d_une_piece_derivee() -> None:
    manifest = Manifest.model_validate(
        {
            "name": "Cale",
            "version": "1.0.0",
            "license": "CC-BY-4.0",
            "entrypoint": "main.scad",
            "description": "Une cale.",
            "authors": ["Camille", "Dominique"],
            "forked_from": "https://github.com/camille/cale",
        }
    )
    piece = Piece(repo_url="https://git.example.org/openparts/cale")
    version = Version(tag="v1.0.0", commit_sha="a" * 40)
    metadata = file_metadata(piece, version, manifest, {"hauteur": 30})
    assert metadata["designer"] == "Camille, Dominique"
    assert metadata["copyright"] == "© Camille, Dominique, licence CC-BY-4.0"
    assert metadata["description"] == (
        "Source : https://git.example.org/openparts/cale (v1.0.0, commit " + "a" * 40 + ")."
        " D'après : https://github.com/camille/cale. Paramètres : hauteur=30."
        " Construit par OpenParts."
    )
