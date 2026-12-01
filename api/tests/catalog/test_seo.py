"""Référencement : robots.txt et plan du site."""

from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from openparts.api.app import create_app
from openparts.api.deps import Resources
from tests.fakes import FakeStorage
from tests.helpers import make_settings
from tests.seed import add_piece, manifest

pytestmark = pytest.mark.db

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}


@pytest.fixture
async def client(connection: AsyncConnection) -> AsyncIterator[httpx.AsyncClient]:
    resources = Resources(
        settings=make_settings(public_api_url="https://pieces.exemple.fr/api"),
        sessionmaker=async_sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ),
        storage=FakeStorage(),
        search=None,
    )
    app = create_app(resources=resources)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            yield http


async def test_robots(client: httpx.AsyncClient) -> None:
    response = await client.get("/robots.txt")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "Disallow: /api/" in response.text
    assert "Sitemap: https://pieces.exemple.fr/sitemap.xml" in response.text


async def test_plan_du_site(client: httpx.AsyncClient, session: AsyncSession) -> None:
    await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    retiree = await add_piece(session, "retiree", [("v1.0.0", manifest("Retirée", "1.0.0"))])
    retiree.hidden_at = dt.datetime.now(dt.UTC)
    await session.flush()

    response = await client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(response.content)  # noqa: S314 (réponse de notre propre API)
    locs = [loc.text for loc in root.findall("s:url/s:loc", NS)]
    site = "https://pieces.exemple.fr"
    for path in ("/", "/comment-ca-marche", "/p/github.com/atelier/cale"):
        assert site + path in locs
        assert site + "/en" + path in locs
    assert not any("retiree" in (loc or "") for loc in locs)
    fiche = next(
        url
        for url in root.findall("s:url", NS)
        if url.findtext("s:loc", namespaces=NS) == site + "/p/github.com/atelier/cale"
    )
    assert fiche.findtext("s:lastmod", namespaces=NS) is not None
    alternates = {link.get("hreflang"): link.get("href") for link in fiche.findall("x:link", NS)}
    assert alternates == {
        "fr": site + "/p/github.com/atelier/cale",
        "en": site + "/en/p/github.com/atelier/cale",
    }


async def test_adresse_de_la_requete_sans_configuration() -> None:
    resources = Resources(settings=make_settings(public_api_url=None), search=None)
    app = create_app(resources=resources)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://local.test") as http:
            response = await http.get("/robots.txt")
    assert "Sitemap: http://local.test/sitemap.xml" in response.text
