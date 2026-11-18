"""Statut, journal et résultats d'un job."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.schemas import ArtifactOut, ErrorOut, JobDetail, JobSummary
from openparts.db.models import Artifact, BuildJob, Piece, Version
from openparts.services.artifacts import download_filename

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get(
    "/{job_id}",
    summary="Détail d'un job",
    response_model=JobDetail,
    responses={404: {"model": ErrorOut}},
)
async def get_job(job_id: uuid.UUID, session: SessionDep, resources: ResourcesDep) -> JobDetail:
    """Statut, journal, erreur lisible, résultat structuré et fichiers produits.

    Les liens de téléchargement sont signés et expirent après quelques minutes.
    """
    job = await session.get(BuildJob, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job introuvable")
    artifacts = list(
        await session.scalars(
            select(Artifact).where(Artifact.build_job_id == job.id).order_by(Artifact.kind)
        )
    )
    storage = resources.storage
    ttl = resources.settings.download_url_ttl_s
    piece = await session.get(Piece, job.piece_id)
    # Une indexation produit les archives de source de plusieurs versions.
    versions = {
        v.id: v
        for v in await session.scalars(
            select(Version).where(Version.id.in_({a.version_id for a in artifacts}))
        )
    }
    outputs: list[ArtifactOut] = []
    for artifact in artifacts:
        url = None
        version = versions.get(artifact.version_id)
        if storage is not None and piece is not None and piece.hidden_at is None and version:
            name = download_filename(piece.repo, version.tag, artifact.kind)
            url = await asyncio.to_thread(storage.presigned_url, artifact.storage_key, name, ttl)
        outputs.append(
            ArtifactOut(
                id=artifact.id,
                kind=artifact.kind,
                content_type=artifact.content_type,
                size_bytes=artifact.size_bytes,
                sha256=artifact.sha256,
                metadata=artifact.meta,
                download_url=url,
            )
        )
    summary = JobSummary.model_validate(job)
    return JobDetail(**summary.model_dump(), log=job.log, result=job.result, artifacts=outputs)
