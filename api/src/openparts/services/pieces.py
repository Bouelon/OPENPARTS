"""Enregistrement des pièces à partir d'une URL de dépôt."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from openparts.db.models import BuildJob, JobKind, Piece
from openparts.repo_url import RepoUrl, parse_repo_url
from openparts.services.jobs import active_job, create_job, dispatch

if TYPE_CHECKING:
    import dramatiq
    from sqlalchemy.ext.asyncio import AsyncSession

    from openparts.config import Settings


@dataclass(frozen=True, slots=True)
class Registration:
    """Résultat de l'enregistrement d'une pièce."""

    piece: Piece
    job: BuildJob
    created: bool
    """Vrai si la pièce vient d'être créée."""
    queued: bool
    """Vrai si un nouveau job d'indexation a été mis en file."""


def parse_settings_url(raw: str, settings: Settings) -> RepoUrl:
    """Valide l'URL selon la configuration (hôtes autorisés)."""
    return parse_repo_url(
        raw, allowed_hosts=settings.allowed_git_hosts, insecure_hosts=settings.insecure_git_hosts
    )


async def register_piece(
    session: AsyncSession, broker: dramatiq.Broker, settings: Settings, raw_url: str
) -> Registration:
    """Crée la pièce si besoin et lance son indexation.

    Si une indexation est déjà en attente ou en cours, elle est renvoyée telle
    quelle : on n'empile pas les demandes.
    Lève :class:`openparts.repo_url.RepoUrlError` si l'URL est refusée.
    """
    repo = parse_settings_url(raw_url, settings)
    piece, created = await _get_or_create(session, repo)

    running = await active_job(session, piece, JobKind.INDEX)
    if running is not None:
        return Registration(piece=piece, job=running, created=created, queued=False)

    job = await create_job(session, JobKind.INDEX, piece)
    await dispatch(session, broker, job)
    return Registration(piece=piece, job=job, created=created, queued=True)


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
