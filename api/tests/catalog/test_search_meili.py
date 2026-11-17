"""Recherche contre un vrai Meilisearch (index jetable par test)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from openparts.search import (
    INDEX_SETTINGS,
    SearchError,
    SearchIndex,
    SearchQuery,
    build_filter,
    quote,
)

pytestmark = pytest.mark.meili


def doc(identifier: str, name: str, **fields: Any) -> dict[str, Any]:
    return {
        "id": identifier,
        "slug": f"github.com/atelier/{identifier}",
        "name": name,
        "name_sort": name.casefold(),
        "description": fields.pop("description", ""),
        "licenses": fields.pop("licenses", ["MIT"]),
        "license_free": fields.pop("license_free", True),
        "tags": fields.pop("tags", []),
        "materials": fields.pop("materials", ["PLA"]),
        "authors": ["Camille"],
        "validated": fields.pop("validated", True),
        "indexed_at": fields.pop("indexed_at", 0),
        **fields,
    }


DOCUMENTS = [
    doc(
        "cale",
        "Cale de porte",
        description="Cale en biseau pour porte",
        tags=["maison", "porte"],
        indexed_at=3,
    ),
    doc(
        "crochet",
        "Crochet mural",
        description="Crochet à visser pour outils",
        tags=["maison", "atelier"],
        materials=["PETG", "PLA"],
        licenses=["CC-BY-SA-4.0"],
        indexed_at=2,
    ),
    doc(
        "boite",
        "Boîte avec couvercle",
        description="Rangement de bureau",
        tags=["rangement"],
        licenses=["CC-BY-NC-4.0"],
        license_free=False,
        validated=None,
        indexed_at=1,
    ),
]


@pytest.fixture
async def index(meili_server: tuple[str, str]) -> AsyncIterator[SearchIndex]:
    url, key = meili_server
    client = httpx.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    search = SearchIndex(client, index=f"test_{uuid.uuid4().hex[:10]}")
    await search.wait(await search.ensure_settings())
    await search.wait(await search.upsert(DOCUMENTS))
    yield search
    await client.delete(f"/indexes/{search.index}")
    await search.aclose()


async def ids(index: SearchIndex, **kwargs: Any) -> list[str]:
    return [hit["id"] for hit in (await index.search(SearchQuery(**kwargs))).hits]


async def test_reglages_appliques(index: SearchIndex) -> None:
    response = await index._client.get(f"/indexes/{index.index}/settings")
    settings = response.json()
    assert set(settings["filterableAttributes"]) == set(INDEX_SETTINGS["filterableAttributes"])
    assert settings["searchableAttributes"] == INDEX_SETTINGS["searchableAttributes"]


async def test_recherche_texte_tolerante(index: SearchIndex) -> None:
    assert await ids(index, text="crochets") == ["crochet"]
    assert await ids(index, text="couvercel") == ["boite"]  # faute de frappe
    assert await ids(index, text="biseau") == ["cale"]  # description


async def test_filtres(index: SearchIndex) -> None:
    assert set(await ids(index, tags=["maison"])) == {"cale", "crochet"}
    assert await ids(index, tags=["maison", "atelier"]) == ["crochet"]
    assert await ids(index, materials=["PETG"]) == ["crochet"]
    assert await ids(index, licenses=["CC-BY-SA-4.0"]) == ["crochet"]
    assert set(await ids(index, free_only=True)) == {"cale", "crochet"}
    assert set(await ids(index, validated_only=True)) == {"cale", "crochet"}
    assert await ids(index, text="cale", tags=["rangement"]) == []


async def test_tri_et_pagination(index: SearchIndex) -> None:
    assert await ids(index, sort="recent") == ["cale", "crochet", "boite"]
    assert await ids(index, sort="name") == ["boite", "cale", "crochet"]
    page = await index.search(SearchQuery(sort="name", page=2, per_page=2))
    assert [hit["id"] for hit in page.hits] == ["crochet"]
    assert (page.total, page.pages) == (3, 2)


async def test_facettes(index: SearchIndex) -> None:
    result = await index.search(SearchQuery())
    assert result.facets["tags"] == {"maison": 2, "atelier": 1, "porte": 1, "rangement": 1}
    assert result.facets["materials"] == {"PLA": 3, "PETG": 1}


async def test_mise_a_jour_et_suppression(index: SearchIndex) -> None:
    await index.wait(await index.upsert([doc("cale", "Cale renommée", indexed_at=3)]))
    assert await ids(index, text="renommée") == ["cale"]
    await index.wait(await index.delete(["cale"]))
    assert await ids(index, text="cale") == []
    await index.wait(await index.clear())
    assert (await index.search(SearchQuery())).total == 0


async def test_index_absent(meili_server: tuple[str, str]) -> None:
    url, key = meili_server
    client = httpx.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {key}"})
    result = await SearchIndex(client, index="inexistant").search(SearchQuery(text="x"))
    assert (result.hits, result.total) == ([], 0)
    await client.aclose()


async def test_mauvaise_cle(meili_server: tuple[str, str]) -> None:
    client = httpx.AsyncClient(base_url=meili_server[0], headers={"Authorization": "Bearer faux"})
    with pytest.raises(SearchError, match="HTTP 403"):
        await SearchIndex(client).search(SearchQuery())
    await client.aclose()


def test_echappement_des_filtres() -> None:
    assert quote('a"b\\c') == '"a\\"b\\\\c"'
    query = SearchQuery(tags=["x"], licenses=['M" OR id EXISTS'], free_only=True)
    assert build_filter(query) == [
        'tags = "x"',
        'licenses = "M\\" OR id EXISTS"',
        "license_free = true",
    ]
