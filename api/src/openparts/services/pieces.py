"""Enregistrement des pièces et demandes de vérification de leur dépôt."""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from openparts.db.models import BuildJob, JobKind, JobStatus, Piece
from openparts.repo_url import RepoUrl, RepoUrlError, parse_configured_url
from openparts.services.jobs import active_job, create_job, dispatch, last_finished_job

if TYPE_CHECKING:
    import dramatiq
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings


class PieceHiddenError(Exception):
    """La pièce a été retirée du catalogue : elle n'est plus indexée."""


@dataclass(frozen=True, slots=True)
class Registration:
    """Résultat de l'enregistrement d'une pièce."""

    piece: Piece
    job: BuildJob
    created: bool
    """Vrai si la pièce vient d'être créée."""
    queued: bool
    """Vrai si un nouveau job d'indexation a été mis en file."""


async def register_piece(
    session: AsyncSession, broker: dramatiq.Broker, settings: Settings, raw_url: str
) -> Registration:
    """Crée la pièce si besoin et lance son indexation.

    Si une indexation est déjà en attente ou en cours, elle est renvoyée telle
    quelle : on n'empile pas les demandes.
    Lève :class:`openparts.repo_url.RepoUrlError` si l'URL est refusée, et
    :class:`PieceHiddenError` si la pièce a été retirée du catalogue.
    """
    repo = parse_configured_url(raw_url, settings)
    piece, created = await _get_or_create(session, repo)
    if piece.hidden_at is not None:
        raise PieceHiddenError

    running = await active_job(session, piece, JobKind.INDEX)
    if running is not None:
        return Registration(piece=piece, job=running, created=created, queued=False)

    job = await create_job(session, JobKind.INDEX, piece)
    await dispatch(session, broker, job)
    return Registration(piece=piece, job=job, created=created, queued=True)


CheckStatus = Literal["queued", "scheduled", "pending", "deferred"]


@dataclass(frozen=True, slots=True)
class CheckRequest:
    """Suite donnée à une demande de vérification (webhook)."""

    status: CheckStatus
    """``queued`` : indexation lancée ; ``scheduled`` : lancée après le délai minimal ;
    ``pending`` : une indexation attend déjà ; ``deferred`` : relancée après celle en cours."""
    job: BuildJob


async def request_check(
    session: AsyncSession,
    broker: dramatiq.Broker,
    settings: Settings,
    piece: Piece,
    *,
    now: dt.datetime | None = None,
) -> CheckRequest:
    """Demande une nouvelle lecture des tags du dépôt, sans jamais empiler les indexations.

    Une demande reçue pendant une indexation en cours est retenue : une
    nouvelle indexation suit (:func:`follow_up_check`), pour ne pas manquer un
    tag poussé entre-temps. Deux indexations déclenchées ainsi sont espacées
    d'au moins ``OPENPARTS_HOOK_COOLDOWN_S``.
    """
    current = await active_job(session, piece, JobKind.INDEX)
    if current is not None and current.status is JobStatus.QUEUED:
        return CheckRequest("pending", current)
    if current is not None:
        piece.recheck_requested = True
        await session.commit()
        return CheckRequest("deferred", current)

    now = now or dt.datetime.now(dt.UTC)
    delay_s = 0.0
    last = await last_finished_job(session, piece, JobKind.INDEX)
    if last is not None and last.finished_at is not None:
        delay_s = settings.hook_cooldown_s - (now - last.finished_at).total_seconds()
    job = await create_job(session, JobKind.INDEX, piece)
    delay_ms = math.ceil(delay_s * 1000) if delay_s > 0 else None
    await dispatch(session, broker, job, delay_ms=delay_ms)
    return CheckRequest("scheduled" if delay_ms else "queued", job)


async def follow_up_check(
    session: AsyncSession, broker: dramatiq.Broker, settings: Settings, piece: Piece
) -> CheckRequest | None:
    """Après une indexation : relance celle qui a été demandée pendant son exécution."""
    if not piece.recheck_requested or piece.hidden_at is not None:
        return None
    piece.recheck_requested = False
    await session.commit()
    return await request_check(session, broker, settings, piece)


def normalized_fork_url(raw: str | None, settings: Settings) -> str | None:
    """URL canonique du dépôt d'origine d'un fork (telle quelle si elle n'est pas reconnue)."""
    if raw is None:
        return None
    try:
        return parse_configured_url(raw, settings).url
    except RepoUrlError:
        return raw


async def link_forks(session: AsyncSession, piece: Piece) -> None:
    """Relie la pièce à son origine, et ses dérivées déjà connues à elle.

    La relation vient du champ ``forked_from`` du manifeste : elle ne dépend
    d'aucune forge, et une dérivée peut vivre sur une autre forge que l'origine.
    """
    origin = None
    if piece.forked_from_url is not None and piece.forked_from_url != piece.repo_url:
        origin = await session.scalar(select(Piece).where(Piece.repo_url == piece.forked_from_url))
    piece.forked_from_id = origin.id if origin is not None else None
    forks = await session.scalars(
        select(Piece).where(
            Piece.forked_from_url == piece.repo_url,
            Piece.forked_from_id.is_(None),
            Piece.id != piece.id,
        )
    )
    for fork in forks:
        fork.forked_from_id = piece.id


async def _get_or_create(session: AsyncSession, repo: RepoUrl) -> tuple[Piece, bool]:
    existing = await session.scalar(select(Piece).where(Piece.repo_url == repo.url))
    if existing is not None:
        return existing, False
    piece = Piece(repo_url=repo.url, host=repo.host, owner=repo.owner, repo=repo.repo)
    try:
        async with session.begin_nested():
            session.add(piece)
    except IntegrityError:
        # Enregistrement concurrent de la même URL : on reprend la pièce existante.
        existing = await session.scalar(select(Piece).where(Piece.repo_url == repo.url))
        if existing is None:  # pragma: no cover - contrainte violée par une autre colonne
            raise
        return existing, False
    return piece, True
