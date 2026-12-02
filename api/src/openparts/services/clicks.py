"""Clics sur les fichiers : total par fichier, par jour et par geste."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from openparts.db.models import Artifact, ClickAction, ClickCount, Piece, Version

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def record_click(session: AsyncSession, artifact_id: uuid.UUID, action: ClickAction) -> bool:
    """Ajoute un clic au total du jour (UTC) ; faux si le fichier n'existe pas."""
    if await session.get(Artifact, artifact_id) is None:
        return False
    today = dt.datetime.now(dt.UTC).date()
    statement = insert(ClickCount).values(
        day=today, artifact_id=artifact_id, action=action, count=1
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["day", "artifact_id", "action"],
            set_={"count": ClickCount.count + 1},
        )
    )
    return True


@dataclass(frozen=True)
class ClickTotal:
    """Total des clics d'une pièce sur une période."""

    slug: str
    downloads: int
    slicer: int


async def click_totals(session: AsyncSession, since: dt.date) -> list[ClickTotal]:
    """Clics par pièce depuis ``since`` (inclus), les plus cliquées d'abord."""
    rows = await session.execute(
        select(Piece.host, Piece.owner, Piece.repo, ClickCount.action, func.sum(ClickCount.count))
        .join(Artifact, Artifact.id == ClickCount.artifact_id)
        .join(Version, Version.id == Artifact.version_id)
        .join(Piece, Piece.id == Version.piece_id)
        .where(ClickCount.day >= since)
        .group_by(Piece.host, Piece.owner, Piece.repo, ClickCount.action)
    )
    totals: dict[str, dict[ClickAction, int]] = {}
    for host, owner, repo, action, count in rows:
        totals.setdefault(f"{host}/{owner}/{repo}", {})[action] = int(count)
    result = [
        ClickTotal(slug, t.get(ClickAction.DOWNLOAD, 0), t.get(ClickAction.SLICER, 0))
        for slug, t in totals.items()
    ]
    return sorted(result, key=lambda c: (-(c.downloads + c.slicer), c.slug))
