"""Index de recherche Meilisearch des pièces.

L'index n'est qu'un cache de la base : il est mis à jour par le worker après
chaque job, et se reconstruit entièrement avec ``openparts-search reindex``.
Les documents sont produits par :func:`openparts.services.catalog.piece_documents`.

Client HTTP minimal (httpx, asynchrone) sur l'API REST de Meilisearch.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import httpx

if TYPE_CHECKING:
    from collections.abc import Sequence

    from openparts.config import Settings

logger = logging.getLogger(__name__)

INDEX = "pieces"

#: Réglages de l'index : champs cherchés (par ordre d'importance), filtres, tris.
INDEX_SETTINGS: dict[str, Any] = {
    "searchableAttributes": [
        "name",
        "tags",
        "description",
        "translations",
        "authors",
        "slug",
    ],
    "filterableAttributes": ["tags", "licenses", "materials", "license_free", "validated"],
    "sortableAttributes": ["indexed_at", "name_sort"],
    "localizedAttributes": [
        {"attributePatterns": ["translations.en.*"], "locales": ["eng"]},
        {"attributePatterns": ["*"], "locales": ["fra"]},
    ],
    "faceting": {"maxValuesPerFacet": 100, "sortFacetValuesBy": {"*": "count"}},
    "pagination": {"maxTotalHits": 10_000},
}

FACETS = ("tags", "licenses", "materials")


class SearchError(RuntimeError):
    """Meilisearch injoignable ou requête refusée."""


@dataclass(frozen=True, slots=True)
class SearchQuery:
    """Recherche plein texte avec filtres (combinés par ET)."""

    text: str = ""
    tags: Sequence[str] = ()
    licenses: Sequence[str] = ()
    materials: Sequence[str] = ()
    free_only: bool = False
    validated_only: bool = False
    sort: str = "relevance"
    page: int = 1
    per_page: int = 20


@dataclass(frozen=True, slots=True)
class SearchResult:
    """Page de résultats et répartition des facettes."""

    hits: list[dict[str, Any]]
    total: int
    pages: int
    facets: dict[str, dict[str, int]] = field(default_factory=dict)


def quote(value: str) -> str:
    """Valeur littérale d'un filtre Meilisearch (guillemets et barres échappés)."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def build_filter(query: SearchQuery) -> list[str | list[str]]:
    """Filtres Meilisearch. Chaque valeur d'un même champ doit être présente (ET)."""
    clauses: list[str | list[str]] = []
    for field_name, values in (
        ("tags", query.tags),
        ("licenses", query.licenses),
        ("materials", query.materials),
    ):
        clauses += [f"{field_name} = {quote(v)}" for v in values]
    if query.free_only:
        clauses.append("license_free = true")
    if query.validated_only:
        clauses.append("validated = true")
    return clauses


_SORTS = {
    "relevance": None,
    "recent": ["indexed_at:desc"],
    "name": ["name_sort:asc"],
}


class SearchIndex:
    """Opérations sur l'index des pièces."""

    def __init__(self, client: httpx.AsyncClient, index: str = INDEX) -> None:
        self._client = client
        self.index = index

    @classmethod
    def from_settings(cls, settings: Settings, timeout_s: float = 10) -> SearchIndex:
        """Client configuré (clé maître : jamais exposée hors du serveur)."""
        return cls(
            httpx.AsyncClient(
                base_url=str(settings.meili_url),
                headers={"Authorization": f"Bearer {settings.meili_master_key.get_secret_value()}"},
                timeout=timeout_s,
            )
        )

    async def aclose(self) -> None:
        """Ferme les connexions."""
        await self._client.aclose()

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise SearchError(f"Meilisearch injoignable ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            raise SearchError(f"Meilisearch : HTTP {response.status_code} {response.text[:300]}")
        return response.json() if response.content else None

    async def ensure_settings(self) -> int:
        """Crée l'index si besoin et applique les réglages (idempotent). Renvoie la tâche."""
        task = await self._call("PATCH", f"/indexes/{self.index}/settings", json=INDEX_SETTINGS)
        return int(task["taskUid"])

    async def upsert(self, documents: list[dict[str, Any]]) -> int | None:
        """Ajoute ou remplace des documents."""
        if not documents:
            return None
        task = await self._call(
            "POST",
            f"/indexes/{self.index}/documents",
            params={"primaryKey": "id"},
            json=documents,
        )
        return int(task["taskUid"])

    async def delete(self, ids: Sequence[str]) -> int | None:
        """Retire des documents."""
        if not ids:
            return None
        task = await self._call(
            "POST", f"/indexes/{self.index}/documents/delete-batch", json=list(ids)
        )
        return int(task["taskUid"])

    async def clear(self) -> int:
        """Vide l'index."""
        task = await self._call("DELETE", f"/indexes/{self.index}/documents")
        return int(task["taskUid"])

    async def wait(self, task_uid: int | None, timeout_s: float = 30) -> None:
        """Attend la fin d'une tâche asynchrone de Meilisearch (outils et tests)."""
        if task_uid is None:
            return
        async with asyncio.timeout(timeout_s):
            while True:
                task = await self._call("GET", f"/tasks/{task_uid}")
                if task["status"] == "succeeded":
                    return
                if task["status"] in {"failed", "canceled"}:
                    raise SearchError(f"tâche {task_uid} : {task.get('error')}")
                await asyncio.sleep(0.05)

    async def search(self, query: SearchQuery) -> SearchResult:
        """Recherche paginée, avec facettes."""
        body: dict[str, Any] = {
            "q": query.text,
            "filter": build_filter(query),
            "facets": list(FACETS),
            "page": query.page,
            "hitsPerPage": query.per_page,
        }
        sort = _SORTS.get(query.sort)
        if sort is not None:
            body["sort"] = sort
        try:
            data = await self._call("POST", f"/indexes/{self.index}/search", json=body)
        except SearchError as exc:
            if "index_not_found" in str(exc):
                return SearchResult(hits=[], total=0, pages=0)
            raise
        return SearchResult(
            hits=list(data["hits"]),
            total=int(data.get("totalHits", 0)),
            pages=int(data.get("totalPages", 0)),
            facets={k: dict(v) for k, v in (data.get("facetDistribution") or {}).items()},
        )
