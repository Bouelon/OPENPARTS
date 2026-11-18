"""Jeu de données de catalogue pour les tests (pièces, versions, jobs, fichiers)."""

from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import Artifact, ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.services.artifacts import SOURCE_PARAMETERS_HASH, parameters_hash

SHA = hashlib.sha256(b"fichier").hexdigest()


def manifest(name: str, version: str, **extra: Any) -> dict[str, Any]:
    return {
        "name": name,
        "version": version,
        "license": extra.pop("license", "CC0-1.0"),
        "description": f"Description de {name}.",
        "entrypoint": "main.scad",
        "authors": [{"name": "Camille"}],
        "parameters": [{"name": "largeur", "type": "number", "default": 10}],
        **extra,
    }


VALIDATION = {
    "passed": True,
    "issues": [],
    "mesh": {
        "watertight": True,
        "winding_consistent": True,
        "volume_mm3": 1000.0,
        "area_mm2": 700.0,
        "size_mm": [20.0, 10.0, 5.0],
        "triangles": 12,
        "vertices": 8,
        "euler_number": 2,
        "issues": [],
    },
    "slicing": {"ok": True, "print_time_s": 3723, "print_time": "1h 2m 3s", "filament_g": 3.68},
}


async def add_piece(
    session: AsyncSession,
    repo: str,
    versions: list[tuple[str, dict[str, Any]]],
    *,
    built: bool = True,
    validation: dict[str, Any] | None = VALIDATION,
    indexed_at: dt.datetime | None = None,
    sources: bool = True,
) -> Piece:
    """Pièce avec ses versions (source archivée) ; la dernière est construite et validée."""
    piece = Piece(
        repo_url=f"https://github.com/atelier/{repo}", host="github.com", owner="atelier", repo=repo
    )
    session.add(piece)
    records: list[Version] = []
    for index, (tag, content) in enumerate(versions):
        version = Version(
            piece=piece,
            tag=tag,
            semver=content["version"],
            commit_sha=f"{index:040d}",
            manifest=content,
        )
        session.add(version)
        records.append(version)
    await session.flush()
    for version in records if sources else []:
        session.add(
            Artifact(
                version_id=version.id,
                kind=ArtifactKind.SOURCE,
                parameters_hash=SOURCE_PARAMETERS_HASH,
                storage_key=f"pieces/{piece.id}/{version.id}/source.tar.gz",
                size_bytes=50,
                sha256=SHA,
                content_type="application/gzip",
                meta={},
            )
        )
    if versions:
        latest = records[-1]
        content = versions[-1][1]
        piece.name = content["name"]
        piece.description = content["description"]
        piece.license = content["license"]
        piece.tags = content.get("tags", [])
        piece.indexed_at = indexed_at or dt.datetime.now(dt.UTC)
        if built:
            build = BuildJob(
                kind=JobKind.BUILD, status=JobStatus.SUCCEEDED, piece=piece, version=latest
            )
            session.add(build)
            await session.flush()
            params = parameters_hash({"largeur": 10})
            for kind, mime in (
                (ArtifactKind.STL, "model/stl"),
                (ArtifactKind.THREEMF, "model/3mf"),
                (ArtifactKind.PNG, "image/png"),
            ):
                session.add(
                    Artifact(
                        version_id=latest.id,
                        build_job_id=build.id,
                        kind=kind,
                        parameters_hash=params,
                        storage_key=f"pieces/{piece.id}/{latest.id}/{params}/piece.{kind.value}",
                        size_bytes=100,
                        sha256=SHA,
                        content_type=mime,
                        meta={},
                    )
                )
            if validation is not None:
                session.add(
                    BuildJob(
                        kind=JobKind.VALIDATE,
                        status=JobStatus.SUCCEEDED,
                        piece=piece,
                        version=latest,
                        result=validation,
                    )
                )
    await session.commit()
    return piece
