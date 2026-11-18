"""Acteurs Dramatiq.

Chaque acteur reçoit l'identifiant d'un job ; l'état est lu et écrit en base
par :func:`openparts_worker.jobs.run_job`, qui enregistre toujours l'issue
(succès, échec lisible ou erreur interne). Pas de nouvel essai automatique :
un job en échec se relance en réindexant la pièce.
"""

from __future__ import annotations

import logging

import dramatiq

from openparts.db.models import JobKind, Piece
from openparts.queue import ACTORS, Queue
from openparts.services.catalog import sync_search
from openparts.services.pieces import follow_up_check
from openparts_worker import valkey
from openparts_worker.building import build_version as build_body
from openparts_worker.context import WorkerContext, get_context
from openparts_worker.indexing import index_piece as index_body
from openparts_worker.jobs import JobBody, run_job
from openparts_worker.validation import validate_version as validate_body

logger = logging.getLogger(__name__)

PING_PREFIX = "openparts:ping:"
PING_TTL_S = 60
MINUTE_MS = 60_000


def ping_key(token: str) -> str:
    """Clé où le worker dépose sa réponse à un ping."""
    return f"{PING_PREFIX}{token}"


@dramatiq.actor(queue_name=Queue.DEFAULT.value, max_retries=0, time_limit=10_000)
def ping(token: str) -> None:
    """Répond « pong » dans Valkey, sous la clé :func:`ping_key`."""
    if not token or len(token) > 64:
        raise ValueError("jeton de ping invalide")
    valkey.get_valkey().set(ping_key(token), "pong", ex=PING_TTL_S)


async def execute(context: WorkerContext, job_id: str, kind: JobKind, body: JobBody) -> None:
    """Exécute le job, puis met à jour l'index de recherche de la pièce, quelle que soit l'issue.

    Après une indexation, relance celle qu'un webhook a demandée pendant son exécution.
    """
    async with context.sessionmaker() as session:
        job = await run_job(session, job_id, kind, body)
        if job is None:
            return
        if context.search is not None:
            await sync_search(session, context.search, [job.piece_id])
        if kind is JobKind.INDEX:
            piece = await session.get_one(Piece, job.piece_id)
            try:
                await follow_up_check(session, context.broker, context.settings, piece)
            except Exception:
                logger.exception("relance de l'indexation de %s impossible", piece.slug)


@dramatiq.actor(
    actor_name=ACTORS[JobKind.INDEX][0],
    queue_name=ACTORS[JobKind.INDEX][1].value,
    max_retries=0,
    time_limit=30 * MINUTE_MS,
)
async def index_piece(job_id: str) -> None:
    """Indexe une pièce : une version par tag git."""
    context = get_context()
    await execute(context, job_id, JobKind.INDEX, lambda s, j, log: index_body(s, j, log, context))


@dramatiq.actor(
    actor_name=ACTORS[JobKind.BUILD][0],
    queue_name=ACTORS[JobKind.BUILD][1].value,
    max_retries=0,
    time_limit=10 * MINUTE_MS,
)
async def build_version(job_id: str) -> None:
    """Construit une version avec OpenSCAD dans le bac à sable."""
    context = get_context()
    await execute(context, job_id, JobKind.BUILD, lambda s, j, log: build_body(s, j, log, context))


@dramatiq.actor(
    actor_name=ACTORS[JobKind.VALIDATE][0],
    queue_name=ACTORS[JobKind.VALIDATE][1].value,
    max_retries=0,
    time_limit=10 * MINUTE_MS,
)
async def validate_version(job_id: str) -> None:
    """Valide le maillage et estime l'impression avec PrusaSlicer."""
    context = get_context()
    await execute(
        context, job_id, JobKind.VALIDATE, lambda s, j, log: validate_body(s, j, log, context)
    )
