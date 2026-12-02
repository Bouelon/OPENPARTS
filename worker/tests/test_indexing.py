"""Indexation : une version par tag, avec un vrai serveur git et une vraie base."""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path
from typing import Any

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from tests.fakes import FakeStorage

from openparts.db.models import (
    Account,
    Artifact,
    ArtifactKind,
    BuildJob,
    JobKind,
    JobStatus,
    Piece,
    UpstreamState,
    Version,
)
from openparts.queue import Queue
from openparts.services.accounts import start_tag_claim, verify_tag
from openparts.services.artifacts import SOURCE_PARAMETERS_HASH
from openparts_worker.archive import extract_archive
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


async def test_image_introuvable(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add(
        "ix",
        "image",
        [
            Snapshot(files("1.0.0", extra="image: photo.png\n"), ["v1.0.0"]),
            Snapshot(
                {**files("1.1.0", extra="image: photo.png\n"), "photo.png": b"png"}, ["v1.1.0"]
            ),
        ],
    )
    piece, job = await index(session, context, url)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert await versions_of(session, piece) == ["v1.1.0"]
    assert job.result is not None
    [error] = job.result["errors"]
    assert error["tag"] == "v1.0.0"
    assert "image introuvable : « photo.png »" in error["message"]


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
    context.settings = context.settings.model_copy(update={"blocked_git_hosts": ("abus.org",)})
    _, job = await index(session, context, "https://git.abus.org/a/b")
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "forge bloquée" in job.error


# --------------------------------------------------------------------------- mémoire des pièces


async def reindex(session: AsyncSession, context: WorkerContext, piece: Piece) -> BuildJob:
    job = BuildJob(kind=JobKind.INDEX, piece=piece)
    session.add(job)
    await session.commit()
    await run_job(
        session,
        str(job.id),
        JobKind.INDEX,
        lambda s, j, log: index_piece(s, j, log, context, resolver=resolver),
    )
    return job


async def sources(session: AsyncSession, piece: Piece) -> dict[str, Artifact]:
    rows = await session.execute(
        select(Version.tag, Artifact)
        .join(Artifact, Artifact.version_id == Version.id)
        .where(Version.piece_id == piece.id, Artifact.kind == ArtifactKind.SOURCE)
    )
    return {row[0]: row[1] for row in rows.all()}


async def upstream(session: AsyncSession, piece: Piece) -> dict[str, UpstreamState]:
    versions = await session.scalars(select(Version).where(Version.piece_id == piece.id))
    return {v.tag: v.upstream for v in versions}


async def test_source_archivee_a_l_indexation(
    session: AsyncSession, context: WorkerContext, git_server: GitServer, tmp_path: Path
) -> None:
    content = {**files("1.0.0"), "lib/vis.scad": b"module vis() {}\n"}
    url = git_server.add("mem", "archive", [Snapshot(content, ["v1.0.0"])])
    piece, job = await index(session, context, url)
    assert job.status is JobStatus.SUCCEEDED, job.log

    [(tag, artifact)] = (await sources(session, piece)).items()
    assert tag == "v1.0.0"
    assert artifact.parameters_hash == SOURCE_PARAMETERS_HASH
    assert artifact.storage_key.endswith("/source.tar.gz")
    assert artifact.content_type == "application/gzip"
    assert artifact.build_job_id == job.id
    storage = context.storage
    assert isinstance(storage, FakeStorage)
    data, _ = storage.objects[artifact.storage_key]
    assert hashlib.sha256(data).hexdigest() == artifact.sha256
    assert artifact.size_bytes == len(data)

    (tmp_path / "a.tar.gz").write_bytes(data)
    extract_archive(tmp_path / "a.tar.gz", tmp_path / "x", max_bytes=10**6, max_files=10)
    found = {
        p.relative_to(tmp_path / "x").as_posix(): p.read_bytes()
        for p in (tmp_path / "x").rglob("*")
        if p.is_file()
    }
    assert found == content
    assert "source archivée" in job.log


async def test_etat_des_tags_dans_le_depot(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add(
        "mem",
        "etats",
        [
            Snapshot(files("1.0.0"), ["v1.0.0"]),
            Snapshot(files("1.1.0"), ["v1.1.0"]),
            Snapshot(files("1.2.0"), ["v1.2.0"]),
        ],
    )
    piece, _ = await index(session, context, url)
    assert set((await upstream(session, piece)).values()) == {UpstreamState.PRESENT}

    # v1.0.0 supprimé, v1.1.0 réécrit sur un autre commit, v1.2.0 intact.
    # (même historique jusqu'à v1.2.0 : son commit ne change pas)
    git_server.replace(
        "mem",
        "etats",
        [
            Snapshot(files("1.0.0"), []),
            Snapshot(files("1.1.0"), []),
            Snapshot(files("1.2.0"), ["v1.2.0"]),
            Snapshot(files("1.1.0", name="Réécrite"), ["v1.1.0"]),
        ],
    )
    job = await reindex(session, context, piece)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert await upstream(session, piece) == {
        "v1.0.0": UpstreamState.REMOVED,
        "v1.1.0": UpstreamState.MOVED,
        "v1.2.0": UpstreamState.PRESENT,
    }
    assert "supprimé du dépôt" in job.log
    # Les versions publiées et leurs sources restent.
    assert sorted(await sources(session, piece)) == ["v1.0.0", "v1.1.0", "v1.2.0"]
    version = await session.scalar(select(Version).where(Version.tag == "v1.1.0"))
    assert version is not None
    assert version.manifest["name"] == "Cale"
    assert version.upstream_changed_at is not None

    # Le tag revient sur son commit d'origine : la version redevient « présente ».
    git_server.replace("mem", "etats", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    await reindex(session, context, piece)
    assert (await upstream(session, piece))["v1.0.0"] is UpstreamState.PRESENT


async def test_tous_les_tags_supprimes(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("mem", "sans-tags", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    piece, _ = await index(session, context, url)
    git_server.replace("mem", "sans-tags", [Snapshot(files("1.0.0"), ["brouillon"])])
    job = await reindex(session, context, piece)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert await upstream(session, piece) == {"v1.0.0": UpstreamState.REMOVED}
    assert piece.name == "Cale"


async def test_depot_disparu_puis_revenu(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    snapshots = [Snapshot(files("1.0.0"), ["v1.0.0"])]
    url = git_server.add("mem", "disparu", snapshots)
    piece, _ = await index(session, context, url)
    assert piece.checked_at is not None
    assert piece.check_failures == 0

    git_server.remove("mem", "disparu")
    first = await reindex(session, context, piece)
    assert first.status is JobStatus.FAILED
    assert first.error == "dépôt introuvable ou privé"
    assert first.result == {"reachable": False}
    assert piece.check_failures == 1
    since = piece.unreachable_since
    assert since is not None

    second = await reindex(session, context, piece)
    assert second.status is JobStatus.FAILED
    assert piece.check_failures == 2
    assert piece.unreachable_since == since  # début de la série conservé

    # La pièce, ses versions et sa source restent.
    assert await versions_of(session, piece) == ["v1.0.0"]
    assert list(await sources(session, piece)) == ["v1.0.0"]

    git_server.replace("mem", "disparu", snapshots)
    back = await reindex(session, context, piece)
    assert back.status is JobStatus.SUCCEEDED, back.log
    assert piece.check_failures == 0
    assert piece.unreachable_since is None


async def test_hote_injoignable_compte_comme_un_echec(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    url = git_server.add("mem", "hote", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    piece, _ = await index(session, context, url)

    async def nxdomain(host: str, port: int) -> list[str]:
        raise OSError("NXDOMAIN")

    job = BuildJob(kind=JobKind.INDEX, piece=piece)
    session.add(job)
    await session.commit()
    await run_job(
        session,
        str(job.id),
        JobKind.INDEX,
        lambda s, j, log: index_piece(s, j, log, context, resolver=nxdomain),
    )
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "hôte introuvable" in job.error
    assert piece.check_failures == 1


async def test_archivage_des_versions_anterieures(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    """Une version indexée avant l'archivage des sources est archivée au passage suivant."""
    url = git_server.add(
        "mem",
        "anterieure",
        [Snapshot(files("1.0.0"), ["v1.0.0"]), Snapshot(files("1.1.0"), ["v1.1.0"])],
    )
    piece, _ = await index(session, context, url)
    await session.execute(delete(Artifact).where(Artifact.kind == ArtifactKind.SOURCE))
    await session.commit()

    job = await reindex(session, context, piece)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert job.result is not None
    assert job.result["archived"] == ["v1.1.0", "v1.0.0"]
    assert sorted(await sources(session, piece)) == ["v1.0.0", "v1.1.0"]
    # Aucune nouvelle version, aucun build.
    assert job.result["created"] == []
    assert job.result["builds"] == []


# --------------------------------------------------------------------------- gestion et forks


async def test_preuve_de_gestion_par_tag(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    snapshots = [Snapshot(files("1.0.0"), ["v1.0.0"])]
    url = git_server.add("gest", "tag", snapshots)
    piece, _ = await index(session, context, url)
    account = Account(provider="github", provider_user_id="1", login="camille")
    session.add(account)
    await session.flush()
    now = dt.datetime.now(dt.UTC)
    claim = await start_tag_claim(session, piece, account, ttl_h=24, now=now)
    await session.commit()
    assert claim.code is not None

    git_server.replace(
        "gest", "tag", [Snapshot(files("1.0.0"), ["v1.0.0", verify_tag(claim.code)])]
    )
    job = await reindex(session, context, piece)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert claim.verified_at is not None
    assert "gestion de la pièce confirmée" in job.log
    # Le tag de vérification n'est pas une version.
    assert await versions_of(session, piece) == ["v1.0.0"]


async def test_lien_de_fork_depuis_le_manifeste(
    session: AsyncSession, context: WorkerContext, git_server: GitServer
) -> None:
    origin_url = git_server.add("gest", "origine", [Snapshot(files("1.0.0"), ["v1.0.0"])])
    origin, _ = await index(session, context, origin_url)
    extra = f"forked_from: https://gitlocal:{git_server.port}/gest/origine\n"
    fork_url = git_server.add(
        "gest", "derivee", [Snapshot(files("1.0.0", name="Dérivée", extra=extra), ["v1.0.0"])]
    )
    fork, job = await index(session, context, fork_url)
    assert job.status is JobStatus.SUCCEEDED, job.log
    assert fork.forked_from_url == f"https://gitlocal:{git_server.port}/gest/origine"
    # L'origine est servie en http dans les tests : l'URL https déclarée ne la désigne pas.
    assert fork.forked_from_id is None
    fork.forked_from_url = origin.repo_url
    await session.commit()
    await reindex(session, context, origin)
    assert fork.forked_from_id == origin.id
