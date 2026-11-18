"""File de tâches Dramatiq sur Valkey, partagée par l'API et le worker.

L'API n'importe pas les acteurs (ils vivent dans le worker) : elle envoie les
messages par nom d'acteur. Chaque message ne transporte que l'identifiant du
job ; tout le reste est lu en base.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

import dramatiq
from dramatiq.brokers.redis import RedisBroker

from openparts.db.models import JobKind

if TYPE_CHECKING:
    from openparts.config import Settings

NAMESPACE = "openparts"


class Queue(StrEnum):
    """Files séparées : un build lent ne retarde pas l'indexation."""

    INDEX = "index"
    BUILD = "build"
    DEFAULT = "default"


#: Acteur et file de chaque type de job.
ACTORS: dict[JobKind, tuple[str, Queue]] = {
    JobKind.INDEX: ("index_piece", Queue.INDEX),
    JobKind.BUILD: ("build_version", Queue.BUILD),
    JobKind.VALIDATE: ("validate_version", Queue.BUILD),
}


def create_broker(settings: Settings) -> RedisBroker:
    """Broker Valkey (protocole Redis)."""
    # RedisBroker.__init__ n'est pas annoté dans Dramatiq 2.2.
    return RedisBroker(url=str(settings.valkey_url), namespace=NAMESPACE)  # type: ignore[no-untyped-call]


def send_job(
    broker: dramatiq.Broker, kind: JobKind, job_id: str, *, delay_ms: int | None = None
) -> str:
    """Met le job en file (après ``delay_ms`` millisecondes) et renvoie l'identifiant du
    message."""
    actor_name, queue = ACTORS[kind]
    message: dramatiq.Message[object] = dramatiq.Message(
        queue_name=queue.value,
        actor_name=actor_name,
        args=(job_id,),
        kwargs={},
        options={},
    )
    return broker.enqueue(message, delay=delay_ms or None).message_id
