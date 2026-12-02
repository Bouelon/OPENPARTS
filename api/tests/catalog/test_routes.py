"""Routes de consultation : liste, fiche, versions, fichiers, recherche."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.db.models import ClickAction, ClickCount, UpstreamState, Version
from openparts.search import SearchError, SearchQuery, SearchResult
from openparts.services.clicks import click_totals
from openparts.services.searches import SearchTotal, search_totals
from tests.fakes import FakeStorage
from tests.helpers import make_settings
from tests.seed import add_piece, manifest

pytestmark = pytest.mark.db


class RecordingSearch:
    def __init__(self) -> None:
        self.queries: list[SearchQuery] = []
        self.hits: list[dict[str, Any]] = []
        self.fail = False

    async def search(self, query: SearchQuery) -> SearchResult:
        if self.fail:
            raise SearchError("Meilisearch arrêté")
        self.queries.append(query)
        return SearchResult(
            hits=self.hits, total=len(self.hits), pages=1, facets={"tags": {"maison": 1}}
        )


@pytest.fixture
def search() -> RecordingSearch:
    return RecordingSearch()


@pytest.fixture
async def client(
    connection: AsyncConnection, search: RecordingSearch
) -> AsyncIterator[httpx.AsyncClient]:
    resources = Resources(
        settings=make_settings(),
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        storage=FakeStorage(),
        search=search,  # type: ignore[arg-type]
    )
    app = create_app(resources=resources)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            yield http


async def test_liste(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0", tags=["maison"]))])
    await add_piece(session, "boite", [("v1.0.0", manifest("Boîte", "1.0.0"))])
    body = (await client.get("/pieces", params={"sort": "name", "per_page": 1})).json()
    assert (body["total"], body["pages"], body["page"], body["per_page"]) == (2, 2, 1, 1)
    [item] = body["items"]
    assert item["name"] == "Boîte"
    assert item["latest_version"] == "v1.0.0"
    assert item["validated"] is True
    assert item["thumbnail_url"].startswith("http://api.test/files/")
    assert item["thumbnail_url"].endswith("?inline=true")


async def test_traductions_dans_la_liste_la_fiche_et_la_version(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    translations = {"en": {"name": "Wedge", "description": "A door wedge."}, "de": {"name": "Keil"}}
    piece = await add_piece(
        session,
        "cale",
        [
            ("v1.0.0", manifest("Cale", "1.0.0", translations={"en": {"name": "Old"}})),
            ("v1.1.0", manifest("Cale", "1.1.0", translations=translations)),
        ],
    )
    await add_piece(session, "boite", [("v1.0.0", manifest("Boîte", "1.0.0"))])
    expected = {
        "en": {"name": "Wedge", "description": "A door wedge."},
        "de": {"name": "Keil", "description": None},
    }
    items = (await client.get("/pieces", params={"sort": "name"})).json()["items"]
    assert [i["translations"] for i in items] == [{}, expected]
    detail = (await client.get(f"/pieces/{piece.id}")).json()
    assert detail["translations"] == expected
    assert detail["latest"]["translations"] == expected
    version = (await client.get(f"/pieces/{piece.id}/versions/v1.0.0")).json()
    assert version["translations"] == {"en": {"name": "Old", "description": None}}


@pytest.mark.parametrize("params", [{"page": 0}, {"per_page": 101}, {"sort": "prix"}])
async def test_liste_parametres_invalides(
    client: httpx.AsyncClient, params: dict[str, Any]
) -> None:
    assert (await client.get("/pieces", params=params)).status_code == 422


async def test_fiche(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(
        session,
        "crochet",
        [
            ("v1.0.0", manifest("Crochet", "1.0.0")),
            (
                "v2.0.0",
                manifest(
                    "Crochet mural",
                    "2.0.0",
                    license="CC-BY-NC-4.0",
                    material=["PETG"],
                    tolerance_mm=0.3,
                    print={"layer_height_mm": 0.2, "infill_percent": 40, "supports": "none"},
                ),
            ),
        ],
    )
    response = await client.get(f"/pieces/{piece.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["slug"] == "github.com/atelier/crochet"
    assert [v["tag"] for v in body["versions"]] == ["v2.0.0", "v1.0.0"]
    assert body["versions"][1]["build_status"] is None
    latest = body["latest"]
    assert latest["tag"] == "v2.0.0"
    assert latest["name"] == "Crochet mural"
    assert latest["license_free"] is False
    assert latest["material"] == ["PETG"]
    assert latest["tolerance_mm"] == 0.3
    assert latest["print"] == {"layer_height_mm": 0.2, "infill_percent": 40, "supports": "none"}
    assert latest["recommended_by"] == "author"
    assert latest["parameters"][0]["name"] == "largeur"
    assert latest["authors"] == [{"name": "Camille", "email": None, "url": None}]
    assert latest["build"]["status"] == "succeeded"
    assert latest["validation"]["passed"] is True
    assert latest["validation"]["mesh"]["watertight"] is True
    assert latest["validation"]["slicing"]["print_time_s"] == 3723
    assert [f["kind"] for f in latest["files"]] == ["stl", "3mf", "png", "source"]
    assert all(f["url"].startswith("http://api.test/files/") for f in latest["files"])

    by_slug = await client.get("/pieces/by-slug/GitHub.com/atelier/Crochet")
    assert by_slug.json()["id"] == str(piece.id)


async def test_fiche_d_une_piece_pas_encore_indexee(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    piece = await add_piece(session, "vide", [])
    body = (await client.get(f"/pieces/{piece.id}")).json()
    assert body["latest"] is None
    assert body["versions"] == []
    assert body["name"] is None


@pytest.mark.parametrize(
    "path",
    [
        f"/pieces/{uuid.uuid4()}",
        "/pieces/by-slug/github.com/personne/rien",
        f"/pieces/{uuid.uuid4()}/versions",
        f"/pieces/{uuid.uuid4()}/versions/v1.0.0",
        f"/files/{uuid.uuid4()}",
    ],
)
async def test_introuvable(client: httpx.AsyncClient, path: str) -> None:
    response = await client.get(path)
    assert response.status_code == 404
    assert response.json()["detail"].endswith("introuvable")


async def test_versions(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(
        session,
        "cale",
        [("v1.0.0", manifest("Cale", "1.0.0")), ("v1.1.0", manifest("Cale", "1.1.0"))],
    )
    versions = (await client.get(f"/pieces/{piece.id}/versions")).json()
    assert [(v["tag"], v["validated"]) for v in versions] == [("v1.1.0", True), ("v1.0.0", None)]
    detail = (await client.get(f"/pieces/{piece.id}/versions/v1.0.0")).json()
    assert detail["semver"] == "1.0.0"
    assert [f["kind"] for f in detail["files"]] == ["source"]  # source archivée, pas de build
    assert detail["build"] is None
    assert (await client.get(f"/pieces/{piece.id}/versions/v9.0.0")).status_code == 404


async def test_telechargement(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    files = (await client.get(f"/pieces/{piece.id}")).json()["latest"]["files"]
    stl = next(f for f in files if f["kind"] == "stl")

    response = await client.get(stl["url"])
    assert response.status_code == 307
    location = urlsplit(response.headers["location"])
    assert location.netloc == "stockage.test"
    assert parse_qs(location.query)["nom"] == ["cale-v1.0.0.stl"]
    assert "inline" not in parse_qs(location.query)
    assert response.headers["cache-control"] == "private, max-age=300"

    png = next(f for f in files if f["kind"] == "png")
    inline = await client.get(png["url"], params={"inline": "true"})
    assert parse_qs(urlsplit(inline.headers["location"]).query)["inline"] == ["1"]


async def test_clics_sur_les_fichiers(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    files = (await client.get(f"/pieces/{piece.id}")).json()["latest"]["files"]
    threemf = next(f for f in files if f["kind"] == "3mf")
    stl = next(f for f in files if f["kind"] == "stl")

    for file, action in [(threemf, "download"), (threemf, "download"), (threemf, "slicer")]:
        response = await client.post(f"/files/{file['id']}/clicks", params={"action": action})
        assert response.status_code == 204
    assert (
        await client.post(f"/files/{stl['id']}/clicks", params={"action": "download"})
    ).status_code == 204

    rows = {(r.artifact_id, r.action): r.count for r in await session.scalars(select(ClickCount))}
    assert rows == {
        (uuid.UUID(threemf["id"]), ClickAction.DOWNLOAD): 2,
        (uuid.UUID(threemf["id"]), ClickAction.SLICER): 1,
        (uuid.UUID(stl["id"]), ClickAction.DOWNLOAD): 1,
    }
    [total] = await click_totals(session, dt.datetime.now(dt.UTC).date())
    assert (total.slug, total.downloads, total.slicer) == ("github.com/atelier/cale", 3, 1)
    assert await click_totals(session, dt.datetime.now(dt.UTC).date() + dt.timedelta(days=1)) == []


@pytest.mark.parametrize(
    ("artifact", "action", "expected"),
    [
        (str(uuid.uuid4()), "download", 404),
        (str(uuid.uuid4()), "visite", 422),
        ("x", "slicer", 422),
    ],
)
async def test_clics_refuses(
    client: httpx.AsyncClient, artifact: str, action: str, expected: int
) -> None:
    response = await client.post(f"/files/{artifact}/clicks", params={"action": action})
    assert response.status_code == expected


async def test_recherche(client: httpx.AsyncClient, search: RecordingSearch) -> None:
    search.hits = [
        {
            "id": str(uuid.uuid4()),
            "slug": "github.com/a/cale",
            "name": "Cale",
            "description": "x",
            "license": "MIT",
            "license_free": True,
            "tags": ["maison"],
            "materials": ["PLA"],
            "authors": ["Camille"],
            "latest_version": "v1.0.0",
            "versions_count": 1,
            "validated": True,
            "print_time_s": None,
            "filament_g": None,
            "size_mm": None,
            "thumbnail_id": None,
            "name_sort": "cale",
            "indexed_at": 1,
        }
    ]
    response = await client.get(
        "/search",
        params=[
            ("q", "  cale "),
            ("tag", "maison"),
            ("tag", "porte"),
            ("license", "MIT"),
            ("material", "PETG"),
            ("free", "true"),
            ("validated", "true"),
            ("sort", "recent"),
            ("page", "2"),
            ("per_page", "5"),
        ],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "cale"
    assert body["items"][0]["name"] == "Cale"
    assert body["items"][0]["thumbnail_url"] is None
    assert body["facets"] == {"tags": {"maison": 1}}
    [query] = search.queries
    assert query == SearchQuery(
        text="cale",
        tags=["maison", "porte"],
        licenses=["MIT"],
        materials=["PETG"],
        free_only=True,
        validated_only=True,
        sort="recent",
        page=2,
        per_page=5,
    )


async def test_recherches_comptees(client: httpx.AsyncClient, session: AsyncSession) -> None:
    today = dt.datetime.now(dt.UTC).date()
    assert (await client.get("/search", params={"q": "  Support   ESP32 "})).status_code == 200
    await client.get("/search", params={"q": "support esp32"})
    await client.get("/search", params={"q": "support esp32", "page": 2})  # page suivante
    await client.get("/search", params={"q": ""})  # simple parcours du catalogue
    await client.get("/search", params={"tag": "maison"})
    # Texte normalisé, compté deux fois ; aucun résultat (index de test vide).
    assert await search_totals(session, today) == [SearchTotal("support esp32", 2, 0)]


@pytest.mark.parametrize(
    "params",
    [
        {"tag": "Majuscule"},
        {"material": "bois"},
        {"license": "MIT OR x"},
        {"q": "x" * 201},
        {"per_page": 0},
    ],
)
async def test_recherche_parametres_invalides(
    client: httpx.AsyncClient, params: dict[str, str]
) -> None:
    assert (await client.get("/search", params=params)).status_code == 422


async def test_recherche_indisponible(client: httpx.AsyncClient, search: RecordingSearch) -> None:
    search.fail = True
    response = await client.get("/search", params={"q": "cale"})
    assert response.status_code == 503
    assert response.json() == {"detail": "recherche indisponible"}


async def test_liens_de_fichiers_nommes(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    files = {
        f["kind"]: f for f in (await client.get(f"/pieces/{piece.id}")).json()["latest"]["files"]
    }
    assert files["3mf"]["filename"] == "cale-v1.0.0.3mf"
    assert files["3mf"]["url"].endswith(f"/files/{files['3mf']['id']}/cale-v1.0.0.3mf")
    response = await client.get(files["3mf"]["url"])
    assert response.status_code == 307
    assert "nom=cale-v1.0.0.3mf" in response.headers["location"]


async def test_adresse_publique_de_l_api(
    connection: AsyncConnection, session: AsyncSession, search: RecordingSearch
) -> None:
    resources = Resources(
        settings=make_settings(public_api_url="https://openparts.example/api"),
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        storage=FakeStorage(),
        search=search,  # type: ignore[arg-type]
    )
    app = create_app(resources=resources)
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api:8000") as http:
            body = (await http.get(f"/pieces/{piece.id}")).json()
    assert body["latest"]["thumbnail_url"].startswith("https://openparts.example/api/files/")
    assert all(
        f["url"].startswith("https://openparts.example/api/files/") for f in body["latest"]["files"]
    )
    assert body["hook_url"] == "https://openparts.example/api/hooks/github.com/atelier/cale"


# --------------------------------------------------------------------------- mémoire des pièces


async def test_etat_du_depot_d_origine(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(
        session,
        "memoire",
        [("v1.0.0", manifest("Cale", "1.0.0")), ("v1.1.0", manifest("Cale", "1.1.0"))],
    )
    body = (await client.get(f"/pieces/{piece.id}")).json()
    assert body["source"] == {"status": "available", "checked_at": None, "unreachable_since": None}
    assert body["hook_url"] == "http://api.test/hooks/github.com/atelier/memoire"
    assert {v["upstream"] for v in body["versions"]} == {"present"}

    since = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    piece.check_failures = 1
    piece.unreachable_since = since
    await session.commit()
    body = (await client.get(f"/pieces/{piece.id}")).json()
    assert body["source"]["status"] == "unreachable"

    # Introuvable après 3 échecs de suite : la fiche reste publiée, avec la source.
    piece.check_failures = 3
    versions = list(await session.scalars(select(Version).where(Version.piece_id == piece.id)))
    for version in versions:
        version.upstream = UpstreamState.REMOVED
    await session.commit()
    body = (await client.get(f"/pieces/{piece.id}")).json()
    assert body["source"]["status"] == "missing"
    assert body["source"]["unreachable_since"].startswith("2026-11-01")
    assert {v["upstream"] for v in body["versions"]} == {"removed"}
    source = next(f for f in body["latest"]["files"] if f["kind"] == "source")
    assert source["filename"] == "memoire-v1.1.0-source.tar.gz"
    assert source["content_type"] == "application/gzip"
    response = await client.get(source["url"])
    assert response.status_code == 307
    assert "nom=memoire-v1.1.0-source.tar.gz" in response.headers["location"]
    listed = (await client.get("/pieces")).json()
    assert [item["slug"] for item in listed["items"]] == ["github.com/atelier/memoire"]


async def test_piece_retiree(client: httpx.AsyncClient, session: AsyncSession) -> None:
    piece = await add_piece(session, "retiree", [("v1.0.0", manifest("Retirée", "1.0.0"))])
    await add_piece(session, "visible", [("v1.0.0", manifest("Visible", "1.0.0"))])
    files = (await client.get(f"/pieces/{piece.id}")).json()["latest"]["files"]
    piece.hidden_at = dt.datetime.now(dt.UTC)
    piece.hidden_reason = "demande de l'auteur"
    await session.commit()

    for path in (
        f"/pieces/{piece.id}",
        "/pieces/by-slug/github.com/atelier/retiree",
        f"/pieces/{piece.id}/versions",
        f"/pieces/{piece.id}/versions/v1.0.0",
        files[0]["url"],
    ):
        response = await client.get(path)
        assert response.status_code == 410, path
        assert response.json()["detail"] == "pièce retirée du catalogue"
    listed = (await client.get("/pieces")).json()
    assert [item["name"] for item in listed["items"]] == ["Visible"]
    assert listed["total"] == 1


# --------------------------------------------------------------------------- forks et gestion


async def test_origine_et_derivees(client: httpx.AsyncClient, session: AsyncSession) -> None:
    origin = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    fork = await add_piece(session, "cale-haute", [("v1.0.0", manifest("Cale haute", "1.0.0"))])
    hidden = await add_piece(session, "cale-cachee", [("v1.0.0", manifest("Cachée", "1.0.0"))])
    for derived in (fork, hidden):
        derived.forked_from_url = origin.repo_url
        derived.forked_from_id = origin.id
    hidden.hidden_at = dt.datetime.now(dt.UTC)
    await session.commit()

    body = (await client.get(f"/pieces/{origin.id}")).json()
    assert body["forked_from"] is None
    assert body["forks"] == [
        {"id": str(fork.id), "slug": "github.com/atelier/cale-haute", "name": "Cale haute"}
    ]
    assert body["managers"] == []
    derived = (await client.get(f"/pieces/{fork.id}")).json()
    assert derived["forked_from"]["slug"] == "github.com/atelier/cale"
    assert derived["forked_from_url"] == "https://github.com/atelier/cale"

    # Origine retirée : plus de lien interne, l'URL déclarée reste.
    origin.hidden_at = dt.datetime.now(dt.UTC)
    await session.commit()
    derived = (await client.get(f"/pieces/{fork.id}")).json()
    assert derived["forked_from"] is None
    assert derived["forked_from_url"] == "https://github.com/atelier/cale"
