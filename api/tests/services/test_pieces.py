"""Demandes de vérification d'un dépôt : jamais d'indexations empilées."""

from __future__ import annotations

import datetime as dt
import time

import dramatiq
import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece
from openparts.queue import Queue
from openparts.services.pieces import (
    PieceHiddenError,
    follow_up_check,
    register_piece,
    request_check,
)
from tests.helpers import make_settings

pytestmark = pytest.mark.db

SETTINGS = make_settings(hook_cooldown_s=60)
NOW = dt.datetime(2026, 11, 18, 12, 0, tzinfo=dt.UTC)


@pytest.fixture
def broker() -> StubBroker:
    stub = StubBroker()
    for queue in Queue:
        stub.declare_queue(queue.value)
    return stub


async def new_piece(session: AsyncSession, name: str = "cale") -> Piece:
    piece = Piece(
        repo_url=f"https://codeberg.org/atelier/{name}",
        host="codeberg.org",
        owner="atelier",
        repo=name,
        name="Cale",
    )
    session.add(piece)
    await session.commit()
    return piece


async def index_jobs(session: AsyncSession, piece: Piece) -> list[BuildJob]:
    return list(
        await session.scalars(
            select(BuildJob).where(BuildJob.piece_id == piece.id, BuildJob.kind == JobKind.INDEX)
        )
    )


def requested(piece: Piece) -> bool:
    """Lu par une fonction : mypy ne fige pas la valeur entre deux assertions."""
    return piece.recheck_requested


def finish(job: BuildJob, at: dt.datetime) -> None:
    job.status = JobStatus.SUCCEEDED
    job.finished_at = at


async def test_premiere_demande_lance_l_indexation(
    session: AsyncSession, broker: StubBroker
) -> None:
    piece = await new_piece(session)
    outcome = await request_check(session, broker, SETTINGS, piece, now=NOW)
    assert outcome.status == "queued"
    assert outcome.job.status is JobStatus.QUEUED
    assert len(broker.queues[Queue.INDEX.value].queue) == 1


async def test_demande_pendant_une_attente(session: AsyncSession, broker: StubBroker) -> None:
    piece = await new_piece(session)
    first = await request_check(session, broker, SETTINGS, piece, now=NOW)
    second = await request_check(session, broker, SETTINGS, piece, now=NOW)
    assert second.status == "pending"
    assert second.job.id == first.job.id
    assert len(await index_jobs(session, piece)) == 1


async def test_demande_pendant_une_indexation_en_cours(
    session: AsyncSession, broker: StubBroker
) -> None:
    piece = await new_piece(session)
    first = await request_check(session, broker, SETTINGS, piece, now=NOW)
    first.job.status = JobStatus.RUNNING
    await session.commit()

    outcome = await request_check(session, broker, SETTINGS, piece, now=NOW)
    assert outcome.status == "deferred"
    assert requested(piece) is True
    assert len(await index_jobs(session, piece)) == 1

    # À la fin de l'indexation en cours, la demande retenue est relancée.
    finish(first.job, dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5))
    await session.commit()
    follow = await follow_up_check(session, broker, SETTINGS, piece)
    assert follow is not None
    assert follow.status == "queued"
    assert requested(piece) is False
    assert len(await index_jobs(session, piece)) == 2
    # Rien à relancer ensuite.
    assert await follow_up_check(session, broker, SETTINGS, piece) is None


async def test_delai_minimal_entre_deux_indexations(
    session: AsyncSession, broker: StubBroker
) -> None:
    piece = await new_piece(session)
    first = await request_check(session, broker, SETTINGS, piece, now=NOW)
    finish(first.job, NOW - dt.timedelta(seconds=20))
    await session.commit()

    outcome = await request_check(session, broker, SETTINGS, piece, now=NOW)
    assert outcome.status == "scheduled"
    # Envoyé dans la file différée de Dramatiq, pas dans la file immédiate.
    assert broker.queues[f"{Queue.INDEX.value}.DQ"].qsize() == 1
    assert broker.queues[Queue.INDEX.value].qsize() == 1  # la première demande
    message = dramatiq.Message.decode(broker.queues[f"{Queue.INDEX.value}.DQ"].queue[0])
    remaining_ms = message.options["eta"] - time.time() * 1000
    assert 35_000 < remaining_ms <= 40_500  # 60 s de délai, dont 20 déjà écoulées


async def test_apres_le_delai_l_indexation_part_tout_de_suite(
    session: AsyncSession, broker: StubBroker
) -> None:
    piece = await new_piece(session)
    first = await request_check(session, broker, SETTINGS, piece, now=NOW)
    finish(first.job, NOW - dt.timedelta(minutes=2))
    await session.commit()
    assert (await request_check(session, broker, SETTINGS, piece, now=NOW)).status == "queued"


async def test_piece_retiree(session: AsyncSession, broker: StubBroker) -> None:
    piece = await new_piece(session, "retiree")
    piece.hidden_at = NOW
    piece.recheck_requested = True
    await session.commit()
    with pytest.raises(PieceHiddenError):
        await register_piece(session, broker, SETTINGS, piece.repo_url)
    assert await follow_up_check(session, broker, SETTINGS, piece) is None
    assert await index_jobs(session, piece) == []
