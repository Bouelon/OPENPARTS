"""Cycle de vie d'un job : démarrage, journal, issue enregistrée."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece
from openparts_worker.jobs import MAX_LOG_CHARS, JobError, JobLog, run_job, start_job


def test_journal_horodate() -> None:
    log = JobLog()
    log.add("première\nseconde")
    log.block("sortie :", "a\nb")
    lines = log.text().splitlines()
    assert lines[0].endswith("] première")
    assert lines[1].endswith("] seconde")
    assert lines[3:] == ["    a", "    b"]


def test_journal_tronque_au_milieu() -> None:
    log = JobLog()
    log.add("DÉBUT")
    for i in range(20_000):
        log.add(f"ligne {i}")
    log.add("FIN")
    text = log.text()
    assert len(text) <= MAX_LOG_CHARS
    assert "DÉBUT" in text
    assert text.endswith("FIN")
    assert "journal tronqué" in text


async def _job(session: AsyncSession, kind: JobKind = JobKind.INDEX) -> BuildJob:
    name = uuid.uuid4().hex
    piece = Piece(repo_url=f"https://github.com/a/{name}", host="github.com", owner="a", repo=name)
    job = BuildJob(kind=kind, piece=piece)
    session.add_all([piece, job])
    await session.commit()
    return job


pytestmark = pytest.mark.db


async def test_succes(session: AsyncSession) -> None:
    job = await _job(session)

    async def body(s: AsyncSession, j: BuildJob, log: JobLog) -> dict[str, Any]:
        assert j.status is JobStatus.RUNNING
        log.add("travail")
        return {"ok": 1}

    await run_job(session, str(job.id), JobKind.INDEX, body)
    assert job.status is JobStatus.SUCCEEDED
    assert job.result == {"ok": 1}
    assert job.attempts == 1
    assert job.started_at is not None
    assert job.finished_at is not None
    assert "travail" in job.log
    assert job.log.endswith("terminé")
    assert job.error is None


async def test_echec_lisible(session: AsyncSession) -> None:
    job = await _job(session)

    async def body(s: AsyncSession, j: BuildJob, log: JobLog) -> None:
        raise JobError("manifeste invalide", {"issues": 2})

    await run_job(session, str(job.id), JobKind.INDEX, body)
    assert job.status is JobStatus.FAILED
    assert job.error == "manifeste invalide"
    assert job.result == {"issues": 2}
    assert "échec : manifeste invalide" in job.log


async def test_erreur_interne_masquee(session: AsyncSession) -> None:
    job = await _job(session)

    async def body(s: AsyncSession, j: BuildJob, log: JobLog) -> None:
        raise KeyError("secret-interne")

    await run_job(session, str(job.id), JobKind.INDEX, body)
    assert job.status is JobStatus.FAILED
    assert job.error == "erreur interne de la plateforme"
    assert "KeyError" in job.log


async def test_job_deja_traite_ou_inconnu(session: AsyncSession) -> None:
    job = await _job(session)
    job.status = JobStatus.SUCCEEDED
    await session.commit()
    assert await start_job(session, str(job.id), JobKind.INDEX) is None
    assert await start_job(session, str(uuid.uuid4()), JobKind.INDEX) is None
    assert await start_job(session, "pas-un-uuid", JobKind.INDEX) is None
    other = await _job(session, JobKind.INDEX)
    assert await start_job(session, str(other.id), JobKind.BUILD) is None
