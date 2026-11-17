"""Contraintes et relations des modèles, vérifiées sur un vrai PostgreSQL."""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version

pytestmark = pytest.mark.db

SHA1 = "a" * 40
SHA256 = hashlib.sha256(b"x").hexdigest()


def _piece(repo: str = "cale") -> Piece:
    return Piece(
        repo_url=f"https://github.com/atelier/{repo}",
        host="github.com",
        owner="atelier",
        repo=repo,
    )


def _version(piece: Piece, tag: str = "v1.0.0", semver: str = "1.0.0") -> Version:
    return Version(piece=piece, tag=tag, semver=semver, commit_sha=SHA1, manifest={"name": "Cale"})


async def test_piece_complete(session: AsyncSession) -> None:
    piece = _piece()
    version = _version(piece)
    job = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add_all([piece, version, job])
    await session.flush()
    artifact = Artifact(
        version=version,
        build_job_id=job.id,
        kind=ArtifactKind.THREEMF,
        parameters_hash=SHA256,
        storage_key=f"pieces/{piece.id}/{version.id}/{SHA256}/piece.3mf",
        size_bytes=1234,
        sha256=SHA256,
        content_type="model/3mf",
    )
    session.add(artifact)
    await session.commit()

    assert piece.slug == "github.com/atelier/cale"
    assert piece.tags == []
    assert piece.created_at is not None
    assert job.status is JobStatus.QUEUED
    assert job.attempts == 0
    assert job.log == ""
    assert artifact.meta == {}

    stored = await session.scalar(text("SELECT kind FROM artifacts"))
    assert stored == "3mf"  # valeur de l'enum, pas son nom


async def test_url_de_depot_unique(session: AsyncSession) -> None:
    other = _piece("autre")
    other.repo_url = _piece().repo_url
    session.add_all([_piece(), other])
    with pytest.raises(IntegrityError, match="uq_pieces_repo_url"):
        await session.flush()


async def test_identite_hote_proprietaire_depot_unique(session: AsyncSession) -> None:
    other = _piece()
    other.repo_url = "https://github.com/atelier/cale.git"
    session.add_all([_piece(), other])
    with pytest.raises(IntegrityError, match="uq_pieces_host_owner_repo"):
        await session.flush()


@pytest.mark.parametrize(
    ("first", "second", "constraint"),
    [
        (("v1.0.0", "1.0.0"), ("v1.0.0", "1.1.0"), "uq_versions_piece_id_tag"),
        (("v1.0.0", "1.0.0"), ("1.0.0", "1.0.0"), "uq_versions_piece_id_semver"),
    ],
)
async def test_versions_uniques_par_piece(
    session: AsyncSession, first: tuple[str, str], second: tuple[str, str], constraint: str
) -> None:
    piece = _piece()
    session.add_all([_version(piece, *first), _version(piece, *second)])
    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()


async def test_meme_tag_pour_deux_pieces_differentes(session: AsyncSession) -> None:
    session.add_all([_version(_piece("a")), _version(_piece("b"))])
    await session.flush()


async def test_un_build_exige_une_version(session: AsyncSession) -> None:
    piece = _piece()
    session.add_all([piece, BuildJob(kind=JobKind.INDEX, piece=piece)])
    await session.flush()  # l'indexation concerne toute la pièce : pas de version
    session.add(BuildJob(kind=JobKind.BUILD, piece=piece))
    with pytest.raises(IntegrityError, match="version_required_for_build"):
        await session.flush()


@pytest.mark.parametrize(
    ("column", "value", "constraint"),
    [
        ("status", "perdu", "ck_build_jobs_job_status"),
        ("kind", "deploy", "ck_build_jobs_job_kind"),
    ],
)
async def test_valeurs_d_enum_controlees_par_la_base(
    session: AsyncSession, column: str, value: str, constraint: str
) -> None:
    piece = _piece()
    session.add(piece)
    await session.flush()
    values = {"kind": "index", "status": "queued", column: value}
    with pytest.raises(IntegrityError, match=constraint):
        await session.execute(
            text(
                "INSERT INTO build_jobs (id, kind, status, piece_id) "
                "VALUES (:id, :kind, :status, :piece_id)"
            ),
            {"id": uuid.uuid4(), "piece_id": piece.id, **values},
        )


async def test_sha_de_commit_controle(session: AsyncSession) -> None:
    piece = _piece()
    version = _version(piece)
    version.commit_sha = "abc"
    session.add(version)
    with pytest.raises(IntegrityError, match="ck_versions_commit_sha_length"):
        await session.flush()


async def test_suppression_en_cascade(session: AsyncSession) -> None:
    piece = _piece()
    version = _version(piece)
    job = BuildJob(kind=JobKind.BUILD, piece=piece, version=version)
    session.add_all([piece, version, job])
    await session.flush()
    session.add(
        Artifact(
            version=version,
            build_job_id=job.id,
            kind=ArtifactKind.STL,
            parameters_hash=SHA256,
            storage_key="k",
            size_bytes=1,
            sha256=SHA256,
            content_type="model/stl",
        )
    )
    await session.flush()

    # Suppression directe en SQL : c'est la base qui doit propager (ON DELETE CASCADE).
    await session.execute(text("DELETE FROM pieces WHERE id = :id"), {"id": piece.id})
    for table in ("versions", "build_jobs", "artifacts"):
        count = await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
        assert count == 0, table


async def test_fork_detache_si_l_origine_disparait(session: AsyncSession) -> None:
    origin = _piece("origine")
    fork = _piece("fork")
    session.add_all([origin, fork])
    await session.flush()
    fork.forked_from_id = origin.id
    await session.flush()

    await session.execute(text("DELETE FROM pieces WHERE id = :id"), {"id": origin.id})
    remaining = await session.scalar(
        select(func.count()).select_from(Piece).where(Piece.forked_from_id.is_(None))
    )
    assert remaining == 1


async def test_recherche_par_tag(session: AsyncSession) -> None:
    piece = _piece()
    piece.tags = ["atelier", "rangement"]
    session.add_all([piece, _piece("autre")])
    await session.flush()
    found = await session.scalars(select(Piece).where(Piece.tags.contains(["rangement"])))
    assert [p.repo for p in found] == ["cale"]


def test_etats_terminaux() -> None:
    assert {s for s in JobStatus if s.is_finished} == {JobStatus.SUCCEEDED, JobStatus.FAILED}
