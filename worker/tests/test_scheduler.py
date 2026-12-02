"""Planificateur : vérification périodique des dépôts, sans webhook."""

from __future__ import annotations

import asyncio
import datetime as dt
import time
from pathlib import Path

import pytest
from dramatiq.brokers.stub import StubBroker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece, SearchCount
from openparts.queue import Queue
from openparts.services.searches import RETENTION_DAYS
from openparts_worker import scheduler
from openparts_worker.context import WorkerContext

pytestmark = pytest.mark.db

NOW = dt.datetime(2026, 11, 18, 12, 0, tzinfo=dt.UTC)


async def piece(session: AsyncSession, repo: str, **fields: object) -> Piece:
    values: dict[str, object] = {"name": "Pièce", **fields}
    record = Piece(
        repo_url=f"https://codeberg.org/sched/{repo}",
        host="codeberg.org",
        owner="sched",
        repo=repo,
        **values,
    )
    session.add(record)
    await session.commit()
    return record


async def index_job(
    session: AsyncSession, target: Piece, created: dt.datetime, status: JobStatus
) -> BuildJob:
    job = BuildJob(kind=JobKind.INDEX, piece=target, status=status, created_at=created)
    session.add(job)
    await session.commit()
    return job


async def test_pieces_a_verifier(session: AsyncSession, context: WorkerContext) -> None:
    never = await piece(session, "jamais")
    old = await piece(session, "ancienne", checked_at=NOW - dt.timedelta(days=2))
    await index_job(session, old, NOW - dt.timedelta(hours=7), JobStatus.SUCCEEDED)
    recent = await piece(session, "recente", checked_at=NOW - dt.timedelta(hours=1))
    await index_job(session, recent, NOW - dt.timedelta(hours=1), JobStatus.SUCCEEDED)
    await piece(session, "non-publiee", name=None)
    await piece(session, "retiree", hidden_at=NOW)

    due = await scheduler.due_pieces(session, context.settings, NOW)
    # Jamais vérifiée d'abord, puis la plus ancienne vérification.
    assert [p.repo for p in due] == [never.repo, old.repo]


async def test_nombre_de_verifications_par_passage(
    session: AsyncSession, context: WorkerContext
) -> None:
    for i in range(4):
        await piece(session, f"lot-{i}")
    context.settings = context.settings.model_copy(update={"recheck_batch": 3})
    assert len(await scheduler.due_pieces(session, context.settings, NOW)) == 3


async def test_passage(session: AsyncSession, context: WorkerContext, broker: StubBroker) -> None:
    due = await piece(session, "a-verifier")
    busy = await piece(session, "occupee")
    # Indexation ancienne mais toujours en attente : pas de seconde indexation.
    await index_job(session, busy, NOW - dt.timedelta(days=1), JobStatus.QUEUED)

    jobs = await scheduler.tick(session, broker, context.settings, NOW)
    assert [job.piece_id for job in jobs] == [due.id]
    assert jobs[0].kind is JobKind.INDEX
    assert jobs[0].message_id is not None
    assert len(broker.queues[Queue.INDEX.value].queue) == 1

    # Passage suivant : l'indexation vient d'être créée, rien de nouveau.
    assert await scheduler.tick(session, broker, context.settings) == []


async def test_efface_les_recherches_de_plus_de_13_mois(
    session: AsyncSession, context: WorkerContext, broker: StubBroker
) -> None:
    today = NOW.date()
    old = today - dt.timedelta(days=RETENTION_DAYS + 1)
    kept = today - dt.timedelta(days=RETENTION_DAYS)
    session.add_all(
        [
            SearchCount(day=old, query="vieux", count=1, results=0),
            SearchCount(day=kept, query="garde", count=1, results=3),
        ]
    )
    await session.commit()
    await scheduler.tick(session, broker, context.settings, NOW)
    assert [row.query for row in await session.scalars(select(SearchCount))] == ["garde"]


async def test_boucle_et_healthcheck(
    session: AsyncSession,
    context: WorkerContext,
    broker: StubBroker,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alive = tmp_path / "alive"
    monkeypatch.setattr(scheduler, "ALIVE_FILE", alive)
    assert not scheduler.healthy(context.settings)
    assert scheduler.main(["--check"]) == 1

    await piece(session, "boucle")
    stop = asyncio.Event()
    calls: list[int] = []
    original = scheduler.tick

    async def tick(*args: object, **kwargs: object) -> list[BuildJob]:
        calls.append(1)
        stop.set()
        return await original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(scheduler, "tick", tick)
    await scheduler.run_forever(context.sessionmaker, broker, context.settings, stop)
    assert calls == [1]
    assert scheduler.healthy(context.settings)
    stale = time.time() + 3 * context.settings.scheduler_tick_s
    assert not scheduler.healthy(context.settings, now=stale)


async def test_une_erreur_n_arrete_pas_la_boucle(
    context: WorkerContext,
    broker: StubBroker,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(scheduler, "ALIVE_FILE", tmp_path / "alive")
    stop = asyncio.Event()

    async def failing(*args: object, **kwargs: object) -> list[BuildJob]:
        stop.set()
        raise RuntimeError("base indisponible")

    monkeypatch.setattr(scheduler, "tick", failing)
    await scheduler.run_forever(context.sessionmaker, broker, context.settings, stop)
    assert (tmp_path / "alive").exists()
