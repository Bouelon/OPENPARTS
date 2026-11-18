"""Ajout d'une pièce et suivi de ses jobs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from openparts.api.deps import ResourcesDep, SessionDep
from openparts.api.schemas import (
    ErrorOut,
    JobSummary,
    PieceIn,
    PieceSummary,
    RegistrationOut,
)
from openparts.db.models import BuildJob, Piece
from openparts.repo_url import RepoUrlError
from openparts.services.pieces import PieceHiddenError, register_piece

router = APIRouter(prefix="/pieces", tags=["pièces"])

MAX_JOBS_LISTED = 100


@router.post(
    "",
    summary="Ajouter une pièce depuis un dépôt git",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=RegistrationOut,
    responses={
        200: {"model": RegistrationOut, "description": "Indexation déjà en cours."},
        410: {"model": ErrorOut, "description": "Pièce retirée du catalogue."},
        422: {"model": ErrorOut, "description": "URL refusée."},
    },
)
async def add_piece(
    body: PieceIn, session: SessionDep, resources: ResourcesDep, response: Response
) -> RegistrationOut:
    """Enregistre le dépôt et lance son indexation (une version par tag git).

    L'opération est asynchrone : suivez le job renvoyé avec `GET /jobs/{id}`.
    Si la pièce existe déjà, une nouvelle indexation est lancée, sauf si une
    indexation est déjà en attente ou en cours (réponse 200).
    """
    if resources.broker is None:  # pragma: no cover - erreur de configuration
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "file de tâches indisponible")
    try:
        registration = await register_piece(
            session, resources.broker, resources.settings, body.repo_url
        )
    except RepoUrlError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except PieceHiddenError as exc:
        raise HTTPException(status.HTTP_410_GONE, "pièce retirée du catalogue") from exc
    if not registration.queued:
        response.status_code = status.HTTP_200_OK
    return RegistrationOut(
        piece=PieceSummary.model_validate(registration.piece),
        job=JobSummary.model_validate(registration.job),
        created=registration.created,
        queued=registration.queued,
    )


@router.get(
    "/{piece_id}/jobs",
    summary="Jobs d'une pièce",
    response_model=list[JobSummary],
    responses={404: {"model": ErrorOut}},
)
async def list_piece_jobs(piece_id: uuid.UUID, session: SessionDep) -> list[JobSummary]:
    """Jobs de la pièce (indexation, builds, validations), du plus récent au plus ancien."""
    if await session.get(Piece, piece_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "pièce introuvable")
    jobs = await session.scalars(
        select(BuildJob)
        .where(BuildJob.piece_id == piece_id)
        .order_by(BuildJob.created_at.desc(), BuildJob.id)
        .limit(MAX_JOBS_LISTED)
    )
    return [JobSummary.model_validate(job) for job in jobs]
