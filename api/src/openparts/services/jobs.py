"""Création et mise en file des jobs."""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece, Version
from openparts.queue import send_job

if TYPE_CHECKING:
    import dramatiq
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def create_job(
    session: AsyncSession,
    kind: JobKind,
    piece: Piece,
    version: Version | None = None,
    *,
    parameters: dict[str, Any] | None = None,
    parameters_hash: str | None = None,
) -> BuildJob:
    """Crée un job en attente (non encore envoyé dans la file).

    ``parameters`` et ``parameters_hash`` désignent une variante (valeurs autres
    que celles par défaut).
    """
    job = BuildJob(
        kind=kind,
        status=JobStatus.QUEUED,
        piece=piece,
        version=version,
        parameters=parameters,
        parameters_hash=parameters_hash,
    )
    session.add(job)
    await session.flush()
    return job


async def dispatch(
    session: AsyncSession, broker: dramatiq.Broker, job: BuildJob, *, delay_ms: int | None = None
) -> None:
    """Valide la transaction, puis envoie le job dans la file (après ``delay_ms``).

    L'ordre compte : le worker doit trouver le job en base quand il reçoit le
    message. Si l'envoi échoue, le job est marqué en échec.
    """
    await session.commit()
    try:
        job.message_id = send_job(broker, job.kind, str(job.id), delay_ms=delay_ms)
    except Exception:
        logger.exception("envoi du job %s impossible", job.id)
        job.status = JobStatus.FAILED
        job.error = "la file de tâches est indisponible ; réessayez plus tard"
        job.finished_at = dt.datetime.now(dt.UTC)
        await session.commit()
        raise
    await session.commit()


async def last_finished_job(session: AsyncSession, piece: Piece, kind: JobKind) -> BuildJob | None:
    """Dernier job terminé du type donné pour cette pièce."""
    return await session.scalar(
        select(BuildJob)
        .where(
            BuildJob.piece_id == piece.id,
            BuildJob.kind == kind,
            BuildJob.finished_at.is_not(None),
        )
        .order_by(BuildJob.finished_at.desc())
        .limit(1)
    )


async def active_job(session: AsyncSession, piece: Piece, kind: JobKind) -> BuildJob | None:
    """Job du type donné encore en attente ou en cours pour cette pièce."""
    return await session.scalar(
        select(BuildJob)
        .where(
            BuildJob.piece_id == piece.id,
            BuildJob.kind == kind,
            BuildJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
        .order_by(BuildJob.created_at.desc())
        .limit(1)
    )
