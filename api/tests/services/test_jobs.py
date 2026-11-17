"""Création et mise en file des jobs."""

from __future__ import annotations

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import JobKind, JobStatus, Piece
from openparts.queue import ACTORS, Queue, send_job
from openparts.services.jobs import active_job, create_job, dispatch


def test_chaque_type_de_job_a_son_acteur() -> None:
    assert set(ACTORS) == set(JobKind)
    assert ACTORS[JobKind.INDEX] == ("index_piece", Queue.INDEX)
    assert ACTORS[JobKind.BUILD][1] is Queue.BUILD


def test_message_envoye() -> None:
    broker = StubBroker()
    broker.declare_queue("build")
    message_id = send_job(broker, JobKind.BUILD, "1234")
    [raw] = broker.queues["build"].queue
    assert message_id.encode() in raw
    assert b'"actor_name":"build_version"' in raw
    assert b'"args":["1234"]' in raw


class BrokenBroker(StubBroker):
    def enqueue(self, message: object, *, delay: int | None = None) -> object:  # type: ignore[override]
        raise ConnectionError("Valkey arrêté")


@pytest.mark.db
async def test_echec_d_envoi_marque_le_job_en_echec(session: AsyncSession) -> None:
    piece = Piece(repo_url="https://github.com/a/b", host="github.com", owner="a", repo="b")
    session.add(piece)
    job = await create_job(session, JobKind.INDEX, piece)
    with pytest.raises(ConnectionError):
        await dispatch(session, BrokenBroker(), job)
    assert job.status is JobStatus.FAILED
    assert job.error is not None
    assert "indisponible" in job.error
    assert job.finished_at is not None
    assert await active_job(session, piece, JobKind.INDEX) is None


@pytest.mark.db
async def test_job_actif(session: AsyncSession) -> None:
    piece = Piece(repo_url="https://github.com/a/b", host="github.com", owner="a", repo="b")
    session.add(piece)
    job = await create_job(session, JobKind.INDEX, piece)
    assert await active_job(session, piece, JobKind.INDEX) is job
    assert await active_job(session, piece, JobKind.BUILD) is None
    job.status = JobStatus.RUNNING
    assert await active_job(session, piece, JobKind.INDEX) is job
    job.status = JobStatus.SUCCEEDED
    assert await active_job(session, piece, JobKind.INDEX) is None
