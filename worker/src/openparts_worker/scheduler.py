"""Planificateur : relit régulièrement les tags de chaque pièce publiée, et efface
les recherches comptées de plus de 13 mois.

C'est la détection des nouvelles versions qui marche avec toutes les forges,
même sans webhook (ou si un webhook a été perdu). C'est aussi elle qui remarque
qu'un dépôt a disparu : la fiche l'indique après plusieurs échecs de suite.

Lancement : ``python -m openparts_worker.scheduler`` (service ``scheduler`` de
Docker Compose). Une seule instance travaille à la fois (verrou PostgreSQL) ;
chaque passage met en file au plus ``OPENPARTS_RECHECK_BATCH`` indexations,
les pièces les moins récemment vérifiées d'abord.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import logging
import signal
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import exists, select, text

from openparts.config import get_settings
from openparts.db import create_engine, create_sessionmaker
from openparts.db.models import BuildJob, JobKind, Piece
from openparts.queue import create_broker
from openparts.services.jobs import active_job, create_job, dispatch
from openparts.services.searches import purge_searches

if TYPE_CHECKING:
    import dramatiq
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from openparts.config import Settings

logger = logging.getLogger("openparts.scheduler")

#: Clé du verrou consultatif PostgreSQL (une seule instance active).
LOCK_KEY = 0x0BE7_5C4E
#: Fichier mis à jour à chaque passage, lu par le healthcheck.
ALIVE_FILE = Path("/tmp/openparts-scheduler-alive")  # noqa: S108


async def due_pieces(session: AsyncSession, settings: Settings, now: dt.datetime) -> list[Piece]:
    """Pièces publiées sans indexation depuis ``OPENPARTS_RECHECK_INTERVAL_H``."""
    cutoff = now - dt.timedelta(hours=settings.recheck_interval_h)
    recent = exists().where(
        BuildJob.piece_id == Piece.id,
        BuildJob.kind == JobKind.INDEX,
        BuildJob.created_at > cutoff,
    )
    return list(
        await session.scalars(
            select(Piece)
            .where(Piece.name.is_not(None), Piece.hidden_at.is_(None), ~recent)
            .order_by(Piece.checked_at.asc().nulls_first(), Piece.id)
            .limit(settings.recheck_batch)
        )
    )


async def tick(
    session: AsyncSession,
    broker: dramatiq.Broker,
    settings: Settings,
    now: dt.datetime | None = None,
) -> list[BuildJob]:
    """Un passage : met en file l'indexation des pièces à vérifier. Renvoie les jobs créés."""
    # Verrou de transaction : les jobs sont créés sous verrou, puis envoyés une fois
    # la transaction validée (une autre instance les voit alors comme récents).
    locked = await session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
    if not locked:
        await session.rollback()
        logger.info("une autre instance du planificateur travaille : passage ignoré")
        return []
    now = now or dt.datetime.now(dt.UTC)
    if purged := await purge_searches(session, now.date()):
        logger.info("%d ligne(s) de recherches de plus de 13 mois effacée(s)", purged)
    jobs: list[BuildJob] = []
    for piece in await due_pieces(session, settings, now):
        if await active_job(session, piece, JobKind.INDEX) is None:
            jobs.append(await create_job(session, JobKind.INDEX, piece))
    await session.commit()
    for job in jobs:
        with contextlib.suppress(Exception):  # job marqué en échec par dispatch
            await dispatch(session, broker, job)
    if jobs:
        logger.info("%d vérification(s) de dépôt mise(s) en file", len(jobs))
    return jobs


async def run_forever(
    sessionmaker: async_sessionmaker[AsyncSession],
    broker: dramatiq.Broker,
    settings: Settings,
    stop: asyncio.Event,
) -> None:
    """Passages successifs jusqu'à ``stop`` ; une erreur n'arrête pas le planificateur."""
    while not stop.is_set():
        try:
            async with sessionmaker() as session:
                await tick(session, broker, settings)
        except Exception:
            logger.exception("passage du planificateur en échec")
        with contextlib.suppress(OSError):
            await asyncio.to_thread(ALIVE_FILE.touch)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=settings.scheduler_tick_s)


def healthy(settings: Settings, now: float | None = None) -> bool:
    """Vrai si le dernier passage date de moins de deux intervalles."""
    try:
        age = (now or time.time()) - ALIVE_FILE.stat().st_mtime
    except OSError:
        return False
    return age < 2 * settings.scheduler_tick_s + 60


async def _main() -> None:
    settings = get_settings()
    engine = create_engine(settings)
    broker = create_broker(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    logger.info(
        "planificateur démarré : vérification toutes les %d h, passage toutes les %d s",
        settings.recheck_interval_h,
        settings.scheduler_tick_s,
    )
    try:
        await run_forever(create_sessionmaker(engine), broker, settings, stop)
    finally:
        broker.close()
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée ; ``--check`` sert de healthcheck Docker."""
    parser = argparse.ArgumentParser(prog="openparts-scheduler")
    parser.add_argument("--check", action="store_true", help="vérifie que le planificateur tourne")
    args = parser.parse_args(argv)
    if args.check:
        return 0 if healthy(get_settings()) else 1
    logging.basicConfig(
        level=get_settings().log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    asyncio.run(_main())
    return 0


if __name__ == "__main__":
    sys.exit(main())
