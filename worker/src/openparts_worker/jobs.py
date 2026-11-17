"""Cycle de vie d'un job côté worker : démarrage, journal, fin."""

from __future__ import annotations

import datetime as dt
import logging
import traceback
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from openparts.db.models import BuildJob, JobKind, JobStatus

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

MAX_LOG_CHARS = 64 * 1024
TRUNCATION_MARK = "\n[… journal tronqué …]\n"


class JobError(Exception):
    """Échec attendu d'un job ; le message, en français, est montré à l'utilisateur."""

    def __init__(self, message: str, result: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.result = result


class JobLog:
    """Journal d'un job, horodaté et borné (début et fin conservés)."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def add(self, message: str) -> None:
        """Ajoute une ligne (ou plusieurs)."""
        now = dt.datetime.now(dt.UTC).strftime("%H:%M:%S")
        for line in message.rstrip("\n").splitlines() or [""]:
            self._lines.append(f"[{now}] {line}")

    def block(self, title: str, text: str) -> None:
        """Ajoute une sortie de programme, indentée."""
        self.add(title)
        self._lines.extend(f"    {line}" for line in text.rstrip("\n").splitlines())

    def text(self) -> str:
        """Journal complet, tronqué au milieu s'il est trop long."""
        full = "\n".join(self._lines)
        if len(full) <= MAX_LOG_CHARS:
            return full
        half = (MAX_LOG_CHARS - len(TRUNCATION_MARK)) // 2
        return full[:half] + TRUNCATION_MARK + full[-half:]


async def start_job(session: AsyncSession, job_id: str, kind: JobKind) -> BuildJob | None:
    """Passe le job à « running ». Renvoie None s'il est inconnu ou déjà traité."""
    try:
        identifier = uuid.UUID(job_id)
    except ValueError:
        logger.error("identifiant de job invalide : %r", job_id)
        return None
    job = await session.scalar(select(BuildJob).where(BuildJob.id == identifier).with_for_update())
    if job is None or job.kind != kind:
        logger.error("job %s introuvable ou de mauvais type", job_id)
        return None
    if job.status is not JobStatus.QUEUED:
        logger.warning("job %s déjà %s : ignoré", job_id, job.status.value)
        return None
    job.status = JobStatus.RUNNING
    job.started_at = dt.datetime.now(dt.UTC)
    job.attempts += 1
    await session.commit()
    return job


async def finish_job(
    session: AsyncSession,
    job: BuildJob,
    log: JobLog,
    *,
    error: str | None = None,
    result: dict[str, Any] | None = None,
) -> None:
    """Termine le job (succès si ``error`` est None)."""
    job.status = JobStatus.FAILED if error else JobStatus.SUCCEEDED
    job.error = error
    job.result = result
    job.log = log.text()
    job.finished_at = dt.datetime.now(dt.UTC)
    await session.commit()


JobBody = Callable[["AsyncSession", BuildJob, JobLog], Awaitable[dict[str, Any] | None]]


async def run_job(
    session: AsyncSession, job_id: str, kind: JobKind, body: JobBody
) -> BuildJob | None:
    """Exécute ``body`` pour le job et enregistre l'issue, quelle qu'elle soit."""
    job = await start_job(session, job_id, kind)
    if job is None:
        return None
    log = JobLog()
    try:
        result = await body(session, job, log)
    except JobError as failure:
        await session.rollback()
        await session.refresh(job)
        log.add(f"échec : {failure}")
        await finish_job(session, job, log, error=str(failure), result=failure.result)
    except Exception as exc:
        logger.exception("erreur interne pendant le job %s", job_id)
        await session.rollback()
        await session.refresh(job)
        log.add(f"erreur interne : {type(exc).__name__}")
        log.block("détail technique :", "".join(traceback.format_exception_only(exc))[-2000:])
        await finish_job(session, job, log, error="erreur interne de la plateforme")
    else:
        log.add("terminé")
        await finish_job(session, job, log, result=result)
    return job
