"""Service de catalogue : état des versions, documents, liste paginée, index."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from openparts.db.models import ArtifactKind, BuildJob, JobKind, JobStatus, Piece, Version
from openparts.services.catalog import (
    list_pieces,
    piece_documents,
    reindex_all,
    source_status,
    sync_search,
    version_states,
    versions_of,
)
from tests.seed import add_piece, manifest

pytestmark = pytest.mark.db


class FakeSearch:
    def __init__(self, *, fail: bool = False) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.fail = fail
        self.calls: list[str] = []

    async def ensure_settings(self) -> int:
        self.calls.append("settings")
        return 1

    async def clear(self) -> int:
        self.calls.append("clear")
        self.documents.clear()
        return 2

    async def upsert(self, documents: list[dict[str, Any]]) -> int | None:
        if self.fail:
            raise RuntimeError("Meilisearch arrêté")
        self.documents.update({d["id"]: d for d in documents})
        return 3

    async def delete(self, ids: list[str]) -> int | None:
        for identifier in ids:
            self.documents.pop(identifier, None)
        return 4

    async def wait(self, task: int | None, timeout_s: float = 30) -> None:
        return None


async def test_versions_triees_par_semver(session: AsyncSession) -> None:
    piece = await add_piece(
        session,
        "cale",
        [
            ("v1.2.0", manifest("Cale", "1.2.0")),
            ("v1.10.0", manifest("Cale", "1.10.0")),
            ("v1.9.0", manifest("Cale", "1.9.0")),
        ],
    )
    versions = (await versions_of(session, [piece.id]))[piece.id]
    assert [v.tag for v in versions] == ["v1.10.0", "v1.9.0", "v1.2.0"]


async def test_etat_d_une_version(session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    version = await session.scalar(select(Version).where(Version.piece_id == piece.id))
    assert version is not None
    # Une validation plus récente, en cours, ne masque pas l'état du dernier job.
    session.add(
        BuildJob(
            kind=JobKind.VALIDATE,
            status=JobStatus.RUNNING,
            piece=piece,
            version=version,
            created_at=dt.datetime.now(dt.UTC) + dt.timedelta(seconds=5),
        )
    )
    await session.commit()
    state = (await version_states(session, [version]))[version.id]
    assert state.build is not None
    assert state.build.status is JobStatus.SUCCEEDED
    assert state.validation is not None
    assert state.validation.status is JobStatus.RUNNING
    assert state.validated is None  # validation en cours
    assert set(state.files) == {
        ArtifactKind.STL,
        ArtifactKind.THREEMF,
        ArtifactKind.PNG,
        ArtifactKind.SOURCE,
    }


async def test_document_de_catalogue(session: AsyncSession) -> None:
    piece = await add_piece(
        session,
        "crochet",
        [
            ("v1.0.0", manifest("Crochet ancien", "1.0.0")),
            (
                "v2.0.0",
                manifest(
                    "Crochet mural",
                    "2.0.0",
                    license="MIT OR CC-BY-NC-4.0",
                    tags=["maison", "atelier"],
                    material=["PETG", "PLA"],
                    translations={"en": {"name": "Wall hook"}},
                ),
            ),
        ],
    )
    document = (await piece_documents(session, [piece]))[piece.id]
    assert document["name"] == "Crochet mural"
    assert document["translations"] == {"en": {"name": "Wall hook", "description": None}}
    assert document["name_sort"] == "crochet mural"
    assert document["slug"] == "github.com/atelier/crochet"
    assert document["license"] == "MIT OR CC-BY-NC-4.0"
    assert document["licenses"] == ["MIT", "CC-BY-NC-4.0"]
    assert document["license_free"] is True
    assert document["tags"] == ["maison", "atelier"]
    assert document["materials"] == ["PETG", "PLA"]
    assert document["authors"] == ["Camille"]
    assert document["latest_version"] == "v2.0.0"
    assert document["versions_count"] == 2
    assert document["validated"] is True
    assert document["print_time_s"] == 3723
    assert document["filament_g"] == 3.68
    assert document["size_mm"] == [20.0, 10.0, 5.0]
    assert document["thumbnail_id"] is not None
    assert isinstance(document["indexed_at"], int)


async def test_document_sans_build_ni_validation(session: AsyncSession) -> None:
    piece = await add_piece(session, "brut", [("v1.0.0", manifest("Brut", "1.0.0"))], built=False)
    document = (await piece_documents(session, [piece]))[piece.id]
    assert document["validated"] is None
    assert document["thumbnail_id"] is None
    assert document["print_time_s"] is None


async def test_liste_paginee_et_triee(session: AsyncSession) -> None:
    now = dt.datetime.now(dt.UTC)
    for index, name in enumerate(["Bravo", "alpha", "Charlie"]):
        await add_piece(
            session,
            name.lower(),
            [("v1.0.0", manifest(name, "1.0.0"))],
            indexed_at=now - dt.timedelta(hours=index),
        )
    session.add(
        Piece(repo_url="https://github.com/a/vide", host="github.com", owner="a", repo="vide")
    )
    await session.commit()

    documents, total = await list_pieces(session, page=1, per_page=2, sort="recent")
    assert total == 3  # la pièce sans version n'est pas publiée
    assert [d["name"] for d in documents] == ["Bravo", "alpha"]
    documents, _ = await list_pieces(session, page=2, per_page=2, sort="recent")
    assert [d["name"] for d in documents] == ["Charlie"]
    documents, _ = await list_pieces(session, page=1, per_page=10, sort="name")
    assert [d["name"] for d in documents] == ["alpha", "Bravo", "Charlie"]


async def test_synchronisation_de_l_index(session: AsyncSession) -> None:
    published = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    empty = Piece(repo_url="https://github.com/a/vide", host="github.com", owner="a", repo="vide")
    session.add(empty)
    await session.commit()
    search = FakeSearch()
    search.documents[str(empty.id)] = {"id": str(empty.id)}  # reste d'un ancien état
    await sync_search(session, search, [published.id, empty.id])  # type: ignore[arg-type]
    assert set(search.documents) == {str(published.id)}


async def test_une_piece_retiree_sort_de_l_index(session: AsyncSession) -> None:
    piece = await add_piece(session, "retiree", [("v1.0.0", manifest("Retirée", "1.0.0"))])
    search = FakeSearch()
    await sync_search(session, search, [piece.id])  # type: ignore[arg-type]
    assert set(search.documents) == {str(piece.id)}
    piece.hidden_at = dt.datetime.now(dt.UTC)
    await session.commit()
    await sync_search(session, search, [piece.id])  # type: ignore[arg-type]
    assert search.documents == {}


def test_etat_du_depot_d_origine() -> None:
    piece = Piece(repo_url="https://a.org/b/c", host="a.org", owner="b", repo="c")
    piece.check_failures = 0
    assert source_status(piece, 3) == "available"
    piece.check_failures = 2
    assert source_status(piece, 3) == "unreachable"
    piece.check_failures = 3
    assert source_status(piece, 3) == "missing"


async def test_echec_de_l_index_sans_erreur(session: AsyncSession) -> None:
    piece = await add_piece(session, "cale", [("v1.0.0", manifest("Cale", "1.0.0"))])
    await sync_search(session, FakeSearch(fail=True), [piece.id])  # type: ignore[arg-type]


async def test_reconstruction_de_l_index(session: AsyncSession) -> None:
    for name in ["a", "b", "c"]:
        await add_piece(session, name, [("v1.0.0", manifest(name.upper(), "1.0.0"))])
    search = FakeSearch()
    search.documents["obsolete"] = {"id": "obsolete"}
    count = await reindex_all(session, search, batch=2)  # type: ignore[arg-type]
    assert count == 3
    assert "obsolete" not in search.documents
    assert search.calls[:2] == ["settings", "clear"]
