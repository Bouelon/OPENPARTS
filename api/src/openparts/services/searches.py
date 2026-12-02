"""Textes recherchés sur le site : total par jour, pour connaître les besoins.

Aucune donnée sur le visiteur : seulement le texte (normalisé), le nombre de fois
où il a été cherché dans la journée et le nombre de résultats obtenus. Les lignes
de plus de ``RETENTION_DAYS`` jours sont effacées par le planificateur.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from openparts.db.models import SearchCount

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

#: Durée de conservation (13 mois, comme les statistiques de fréquentation).
RETENTION_DAYS = 395
MAX_QUERY_LENGTH = 100


def normalize(text: str) -> str:
    """Minuscules, espaces réduits, longueur bornée."""
    return " ".join(text.lower().split())[:MAX_QUERY_LENGTH].strip()


async def record_search(session: AsyncSession, text: str, results: int) -> None:
    """Ajoute une recherche au total du jour (UTC) ; rien pour un texte vide."""
    query = normalize(text)
    if not query:
        return
    statement = insert(SearchCount).values(
        day=dt.datetime.now(dt.UTC).date(), query=query, count=1, results=results
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["day", "query"],
            set_={"count": SearchCount.count + 1, "results": statement.excluded.results},
        )
    )


async def purge_searches(session: AsyncSession, today: dt.date) -> int:
    """Efface les lignes plus anciennes que la durée de conservation ; renvoie leur nombre."""
    cutoff = today - dt.timedelta(days=RETENTION_DAYS)
    result = await session.execute(delete(SearchCount).where(SearchCount.day < cutoff))
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


@dataclass(frozen=True)
class SearchTotal:
    """Total d'un texte recherché sur une période."""

    query: str
    count: int
    results: int
    """Résultats à la recherche la plus récente."""


async def search_totals(session: AsyncSession, since: dt.date) -> list[SearchTotal]:
    """Textes recherchés depuis ``since`` (inclus), les plus fréquents d'abord."""
    rows = await session.execute(
        select(SearchCount.query, SearchCount.count, SearchCount.results)
        .where(SearchCount.day >= since)
        .order_by(SearchCount.day)
    )
    counts: dict[str, int] = {}
    results: dict[str, int] = {}
    for query, count, res in rows:  # du plus ancien au plus récent : le dernier gagne
        counts[query] = counts.get(query, 0) + count
        results[query] = res
    totals = [SearchTotal(q, c, results[q]) for q, c in counts.items()]
    return sorted(totals, key=lambda t: (-t.count, t.query))
