"""Pièces semblables : comparaison des vecteurs de similarité des vignettes."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import AsyncIterator, Sequence

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from openparts.api.app import create_app
from openparts.api.deps import Resources
from openparts.db.models import Piece, Version
from tests.fakes import FakeStorage
from tests.helpers import make_settings
from tests.seed import add_piece, manifest

pytestmark = pytest.mark.db


@pytest.fixture
async def client(connection: AsyncConnection) -> AsyncIterator[httpx.AsyncClient]:
    resources = Resources(
        settings=make_settings(),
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


def vecteur(*composantes: float) -> list[float]:
    """Vecteur de 768 nombres, normalisé, dont les premières composantes sont données."""
    norme = math.sqrt(sum(c * c for c in composantes))
    return [c / norme for c in composantes] + [0.0] * (768 - len(composantes))


async def piece(
    session: AsyncSession,
    repo: str,
    embedding: Sequence[float] | None,
    *,
    model: str = "m1",
    versions: Sequence[str] = ("1.0.0",),
) -> Piece:
    """Pièce publiée dont la dernière version a le vecteur donné."""
    created = await add_piece(
        session, repo, [(f"v{v}", manifest(repo.capitalize(), v)) for v in versions]
    )
    latest = await session.scalar(
        select(Version).where(Version.piece_id == created.id, Version.semver == versions[-1])
    )
    assert latest is not None
    if embedding is not None:
        latest.embedding = list(embedding)
        latest.embedding_model = model
    await session.flush()
    return created


async def test_pieces_semblables_par_ordre_de_proximite(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    bouton = await piece(session, "bouton", vecteur(1, 0, 0))
    await piece(session, "molette", vecteur(0.9, 0.1, 0))
    await piece(session, "poignee", vecteur(0.7, 0.7, 0))
    await piece(session, "equerre", vecteur(0, 0, 1))  # trop différente (cosinus 0)
    await piece(session, "sans-vecteur", None)
    await piece(session, "autre-modele", vecteur(1, 0, 0), model="m2")
    response = await client.get(f"/pieces/{bouton.id}/similar")
    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body] == ["Molette", "Poignee"]
    assert body[0]["score"] == pytest.approx(0.9939, abs=1e-4)
    assert body[1]["score"] == pytest.approx(0.7071, abs=1e-4)
    assert body[0]["thumbnail_url"].startswith("http://api.test/files/")
    # La limite s'applique après le tri.
    limited = (await client.get(f"/pieces/{bouton.id}/similar", params={"limit": 1})).json()
    assert [item["name"] for item in limited] == ["Molette"]


async def test_seule_la_derniere_version_compte(
    client: httpx.AsyncClient, session: AsyncSession
) -> None:
    bouton = await piece(session, "bouton", vecteur(1, 0))
    molette = await piece(session, "molette", vecteur(0, 1), versions=("1.0.0", "2.0.0"))
    ancienne = await session.scalar(
        select(Version).where(Version.piece_id == molette.id, Version.semver == "1.0.0")
    )
    assert ancienne is not None
    ancienne.embedding, ancienne.embedding_model = vecteur(1, 0), "m1"
    await session.flush()
    assert (await client.get(f"/pieces/{bouton.id}/similar")).json() == []


async def test_pieces_retirees_exclues(client: httpx.AsyncClient, session: AsyncSession) -> None:
    bouton = await piece(session, "bouton", vecteur(1, 0))
    molette = await piece(session, "molette", vecteur(1, 0))
    molette.hidden_at = dt.datetime.now(dt.UTC)
    await session.flush()
    assert (await client.get(f"/pieces/{bouton.id}/similar")).json() == []
    assert (await client.get(f"/pieces/{molette.id}/similar")).status_code == 410


async def test_sans_vecteur_liste_vide(client: httpx.AsyncClient, session: AsyncSession) -> None:
    bouton = await piece(session, "bouton", None)
    await piece(session, "molette", vecteur(1, 0))
    assert (await client.get(f"/pieces/{bouton.id}/similar")).json() == []


@pytest.mark.parametrize("limit", [0, 21])
async def test_limite_bornee(client: httpx.AsyncClient, session: AsyncSession, limit: int) -> None:
    bouton = await piece(session, "bouton", vecteur(1, 0))
    response = await client.get(f"/pieces/{bouton.id}/similar", params={"limit": limit})
    assert response.status_code == 422


async def test_piece_inconnue(client: httpx.AsyncClient) -> None:
    response = await client.get("/pieces/00000000-0000-0000-0000-000000000000/similar")
    assert response.status_code == 404
